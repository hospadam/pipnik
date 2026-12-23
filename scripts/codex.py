#!/usr/bin/env python3
"""Checks that Pipnik understands the Codex on this Mac. Worth a run after each update of Codex.

    scripts/codex.py                every situation, several at a time; takes about a minute
    scripts/codex.py rule patch     just these
    scripts/codex.py rule -v        with everything that was said and logged

What Pipnik goes by is not documented, see host/agents.py. So this has the real Codex work through whatever
matters, in a folder of its own, with a stand-in for the model that tells it what to do. That takes no
account, costs nothing, and involves nobody else. Codex tells the app it runs in when it waits for somebody,
and that is compared with what Pipnik makes of its log and its processes.
"""

import argparse
import collections
import copy
import http.server
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "host"))

import agents  # noqa: E402
import programs  # noqa: E402

AT_ONCE = 20  # situations
GIVE_UP = 80  # seconds for one of them
STOP = threading.Event()

MODEL = "gpt-5.5-codex"
CONFIG = """
model = "%(model)s"
model_provider = "stand-in"
approval_policy = %(policy)s
sandbox_mode = "workspace-write"
check_for_update_on_startup = false
[sandbox_workspace_write]
exclude_tmpdir_env_var = true
exclude_slash_tmp = true
[analytics]
enabled = false
[features]
plugins = false
apps = false
code_mode = %(scripts)s
code_mode_only = %(scripts)s
[model_providers.stand-in]
name = "stand-in"
base_url = "http://127.0.0.1:%(port)d/v1"
wire_api = "responses"
requires_openai_auth = false
request_max_retries = 0
stream_max_retries = 0
[mcp_servers.asker]
command = %(python)s
args = [%(this)s, "--mcp-server"]
"""
HOOK = """
[[hooks.PostToolUse]]
matcher = "Bash"
[[hooks.PostToolUse.hooks]]
type = "command"
command = "%s"
"""
TRUST = """
[hooks.state.%s]
trusted_hash = %s
"""
ON_REQUEST = '"on-request"'
ONLY_MCP = "{ granular = { sandbox_approval = false, rules = false, mcp_elicitations = true } }"

# ---------------------------------------------------------------------------
# The situations
# ---------------------------------------------------------------------------


def command(cmd, **more):
    return "exec_command", dict({"cmd": cmd, "yield_time_ms": 10000}, **more)


def outside(cmd, **more):
    return command(cmd, sandbox_permissions="require_escalated", justification="May I?", **more)


def slow(seconds):
    return "mcp__asker__wait", {"seconds": seconds}


def allowed(program):
    """What Codex saves when you tell it not to ask about a program again."""
    return 'prefix_rule(pattern=["%s"], decision="allow")' % program


PATCH = "apply_patch", "*** Begin Patch\n*** Add File: ../elsewhere.txt\n+hello\n*** End Patch"
TYPING = "write_stdin", {"session_id": "the last", "chars": "hello\n"}
MCP = "mcp__asker__ask", {}
QUESTION = "request_user_input", {"questions": [{"id": "q", "header": "Colour", "question": "Which one?", "options": [
    {"label": "Red", "description": "It is red"}, {"label": "Blue", "description": "It is blue"}]}]}


class Case:
    """Something that Codex does: a few calls at once, one step after another.

    Newer models put them in scripts, older ones make them one by one, so there are two of each. `within`
    tells for both how many seconds Pipnik has to notice that Codex waits. None if it never does, and then
    Pipnik must not say so.
    """

    def __init__(self, name, about, *steps, within=(None, None), **more):
        self.name, self.about, self.steps, self.within = name, about, steps, within
        self.scripts = False
        self.rules = ""
        self.policy = ON_REQUEST
        self.hook = None  # command that follows every other
        self.pragma = ""  # first line of the scripts
        self.at_once = False  # all steps in one script
        self.pause = 0  # seconds that the model goes on writing after what it wants done
        self.meanwhile = None  # steps of a second conversation in the same app
        self.__dict__.update(more)

    def with_scripts(self):
        case = copy.copy(self)
        case.name, case.scripts = self.name + "-script", True
        return case

    @property
    def limit(self):
        return self.within[self.scripts]

    def answers(self):
        """What the model says in each conversation, one answer per step."""
        return [self.scripted(steps) if self.scripts else [[item(*call) for call in step] for step in steps]
                for steps in (self.steps, self.meanwhile) if steps]

    def scripted(self, steps):
        if steps[0][0] is QUESTION:
            return [[item(*QUESTION)]]  # scripts cannot ask
        sources = ["text(JSON.stringify(await Promise.all([%s])));" % ", ".join(
            "tools.%s(%s)" % (name, json.dumps(arguments)) for name, arguments in step) for step in steps]
        return [[item("exec", self.pragma + source)] for source in (["\n".join(sources)] if self.at_once else sources)]


def item(name, arguments):
    """A call, the way the model would make it."""
    if isinstance(arguments, str):
        return {"type": "custom_tool_call", "name": name, "input": arguments}
    call = {"type": "function_call", "name": name, "arguments": json.dumps(arguments)}
    if name.startswith("mcp__"):
        call["namespace"], call["name"] = name.rsplit("__", 1)
    return call


SOON, LATE = (5, 5), (15, 36)  # what asks to leave the sandbox, and what only shows by taking too long
BOTH = [
    Case("command", "a command that is to leave the sandbox", [outside("sleep 5")], within=SOON),
    Case("rule", "the same, but a saved rule allows it", [outside("sleep 9")], rules=allowed("sleep")),
    Case("prompt", "a command that a saved rule wants to be asked about", [command("sleep 4")], within=LATE,
         rules='prefix_rule(pattern=["sleep"], decision="prompt")'),
    Case("deletion", "a command that deletes a folder", [command("rm -rf build")], within=LATE),
    Case("unhurried", "the same, and it may take its time", [command("rm -rf build", yield_time_ms=120000)], within=(36, 36)),
    Case("patch", "a file outside of the project", [PATCH], within=LATE),
    Case("typing", "something typed into a program that is outside of the sandbox", [outside("head -1", yield_time_ms=1000, tty=True)], [TYPING],
         within=LATE, rules=allowed("head")),
    Case("long", "a long command that may run", [command("sleep 13")]),
    Case("hook", "a command that is followed by a slow hook", [command("sleep 1")], hook="sleep 30"),
    Case("slow-tool", "a slow tool of an MCP server, called like one of Codex's own", [slow(20)]),
    Case("next-to", "one that waits next to one that runs", [outside("sleep 4"), command("sleep 6")], within=(5, 41)),
    Case("other-way", "the same, the other way round", [command("sleep 20"), outside("sleep 4")], within=(5, 26)),
    Case("beside", "one that a saved rule allows, next to one that runs", [command("sleep 9"), outside("true")], rules=allowed("true")),
    Case("writing", "the same, while the model writes on", [outside("true")], pause=9, rules=allowed("true")),
    Case("after", "one that waits after one that ran", [command("sleep 4")], [outside("sleep 4")], within=(5, 40), at_once=True),
    Case("behind", "one that waits while something goes on in the background",
         [command("sleep 60", yield_time_ms=1000)], [outside("sleep 4")], within=SOON),
    Case("two", "one that waits while another conversation goes on", [outside("sleep 5")], within=SOON,
         meanwhile=[[command("sleep 3")]] * 4),
    Case("question", "a question", [QUESTION], within=(2, 2)),
]
SCRIPTS = [
    Case("yield", "one that waits, from a script that does not wait for it", [outside("sleep 9")], within=(None, 5),
         pragma='// @exec: {"yield_time_ms": 3000}\n'),
    Case("mcp", "a question of an MCP server", [MCP], within=(None, 36), policy=ONLY_MCP),
    Case("then-slow", "one that a saved rule allows, and then something slow", [outside("true")], [slow(20)], at_once=True,
         rules=allowed("true")),
    Case("slow-then", "something slow, and then one that waits", [slow(8)], [outside("sleep 4")], within=(None, 5), at_once=True),
]
CASES = [c for case in BOTH for c in (case, case.with_scripts())] + [case.with_scripts() for case in SCRIPTS]


# ---------------------------------------------------------------------------
# What Codex works with
# ---------------------------------------------------------------------------


class Model(http.server.BaseHTTPRequestHandler):
    """Has a conversation do what it is there for, waits for what is not done by then, and calls it a day."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, kind, *parts):
        """Sends the parts of an answer, the last one after a while if the case says so."""
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(sum(map(len, parts))))
        self.end_headers()
        for i, part in enumerate(parts):
            STOP.wait(self.server.pause if i else 0)
            self.wfile.write(part)

    def do_GET(self):
        self.reply("application/json", b'{"models": [], "data": []}')

    def do_POST(self):
        said = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["input"]
        answers = self.server.answers[int(re.search(r"This is conversation (\d)", json.dumps(said)).group(1))]
        last = json.dumps(next((it for it in reversed(said) if it["type"].endswith("_output")), None))
        script, process = re.search(r"Script running with cell ID (\w+)", last), re.search(r"session[_ ]id\W+(\d+)", last, re.I)
        if script:
            items = [item("wait", {"cell_id": script.group(1), "yield_time_ms": 10000})]
        elif answers:
            items = json.loads(json.dumps(answers.pop(0)).replace(r'\"the last\"', process.group(1) if process else "0"))
        elif process and not self.server.scripts:
            items = [item("write_stdin", {"session_id": int(process.group(1)), "chars": "", "yield_time_ms": 10000})]
        else:
            items = [{"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Done."}]}]
        self.server.count += 1
        ids = ["%d-%d" % (self.server.count, n) for n in range(len(items))]
        usage = {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}
        events = [
            {"type": "response.created", "response": {"id": "r"}},
            *({"type": "response.output_item.done", "item": dict(it, id="i" + n, call_id="c" + n)} for n, it in zip(ids, items)),
            {"type": "response.completed", "response": {"id": "r", "usage": usage}},
        ]
        lines = ["event: %s\ndata: %s\n\n" % (e["type"], json.dumps(e)) for e in events]
        self.reply("text/event-stream", "".join(lines[:-1]).encode(), lines[-1].encode())


def mcp_server():
    """One with two tools: `ask` has a question, and `wait` takes its time."""
    read_only = {"inputSchema": {"type": "object"}, "annotations": {"readOnlyHint": True}}
    call = None
    for line in sys.stdin:
        asked = json.loads(line)
        method, answer = asked.get("method"), {"id": asked.get("id"), "result": {}}
        thanks = {"content": [{"type": "text", "text": "Thanks"}]}
        if method == "initialize":
            answer["result"] = {"protocolVersion": asked["params"]["protocolVersion"], "capabilities": {"tools": {}},
                                "serverInfo": {"name": "asker", "version": "1"}}
        elif method == "tools/list":
            answer["result"] = {"tools": [dict(read_only, name=name, description=name) for name in ("ask", "wait")]}
        elif method == "tools/call" and asked["params"]["name"] == "wait":
            time.sleep(asked["params"]["arguments"]["seconds"])
            answer["result"] = thanks
        elif method == "tools/call":
            call = asked["id"]
            schema = {"type": "object", "properties": {"colour": {"type": "string"}}}
            answer = {"id": "q", "method": "elicitation/create", "params": {"message": "Which one?", "requestedSchema": schema}}
        elif asked.get("id") == "q":
            answer = {"id": call, "result": thanks}
        if answer["id"] is not None:
            print(json.dumps(dict(answer, jsonrpc="2.0")), flush=True)


class Codex:
    """The real one, the way an app runs it."""

    def __init__(self, home):
        env = {k: v for k, v in os.environ.items() if not re.match("CODEX|OPENAI", k)}
        self.proc = subprocess.Popen([programs.find("codex"), "app-server"], cwd=home, env=dict(env, CODEX_HOME=home),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.said, self.count = queue.Queue(), 0
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for line in self.proc.stdout:
            self.said.put(json.loads(line))

    def send(self, **message):
        self.proc.stdin.write(json.dumps(message).encode() + b"\n")
        self.proc.stdin.flush()

    def ask(self, method, **params):
        self.count += 1
        self.send(id=self.count, method=method, params=params)
        while True:
            m = self.said.get(timeout=30)
            if m.get("id") == self.count and "method" not in m:
                if "error" in m:
                    raise RuntimeError("%s: %s" % (method, m["error"]))
                return m["result"]

    def answer(self, request):
        if request["method"] == "item/tool/requestUserInput":
            result = {"answers": {"q": {"answers": ["Red"]}}}
        elif request["method"] == "mcpServer/elicitation/request":
            result = {"action": "accept", "content": {"colour": "Red"}}
        else:
            result = {"decision": "accept"}
        self.send(id=request["id"], result=result)

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


# ---------------------------------------------------------------------------
# The comparison
# ---------------------------------------------------------------------------

# One look at one conversation: after how many seconds, which one, how it is, and what Pipnik says.
Look = collections.namedtuple("Look", "at talk really says")


def play(case):
    """Has Codex go through one situation. Returns every Look at it, and notes on what happened when."""
    home = os.path.realpath(tempfile.mkdtemp(prefix="pipnik-codex-"))
    model = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
    model.answers, model.scripts, model.pause, model.count = case.answers(), case.scripts, case.pause, 0
    threading.Thread(target=model.serve_forever, daemon=True).start()
    codex = None
    try:
        os.mkdir(os.path.join(home, "rules"))
        with open(os.path.join(home, "rules", "default.rules"), "w") as f:
            f.write(case.rules + "\n")
        with open(os.path.join(home, "config.toml"), "w") as f:
            f.write(CONFIG % {"model": MODEL, "policy": case.policy, "scripts": str(case.scripts).lower(), "port": model.server_port,
                              "python": json.dumps(sys.executable), "this": json.dumps(os.path.abspath(__file__))})
            f.write(HOOK % case.hook if case.hook else "")
        codex = Codex(home)
        return watch(codex, case, home, begin(codex, case, home, len(model.answers)))
    finally:
        if codex:
            codex.close()
        model.shutdown()
        model.server_close()
        shutil.rmtree(home, ignore_errors=True)


def begin(codex, case, home, count):
    """Starts that many conversations, each in a folder of its own. Returns {id: name of the folder}."""
    codex.ask("initialize", clientInfo={"name": "pipnik", "title": "Pipnik", "version": "1"}, capabilities={"experimentalApi": True})
    codex.send(method="initialized")
    if case.hook:
        with open(os.path.join(home, "config.toml"), "a") as f:
            for hook in codex.ask("hooks/list", cwds=[home])["data"][0]["hooks"]:
                f.write(TRUST % (json.dumps(hook["key"]), json.dumps(hook["currentHash"])))
    talks = {}
    for n in range(count):
        folder = os.path.join(home, "talk%d" % n)
        os.makedirs(os.path.join(folder, "build"))
        talks[codex.ask("thread/start", cwd=folder)["thread"]["id"]] = os.path.basename(folder)
    # In plan mode, Codex may ask questions.
    how = {"collaborationMode": {"mode": "plan", "settings": {"model": MODEL}}} if QUESTION in case.steps[0] else {}
    for n, thread in enumerate(talks):
        codex.ask("turn/start", threadId=thread, input=[{"type": "text", "text": "This is conversation %d" % n}], **how)
    return talks


def watch(codex, case, home, talks):
    """Compares, twice a second until all is done. What Codex asks for gets a yes once Pipnik should know."""
    feeder = agents.CodexAgents(os.path.join(home, "sessions"))
    begun, waiting, done, looks, notes = time.time(), {}, {}, [], []
    while len(done) < len(talks) or time.time() - max(done.values()) < 2:
        if STOP.wait(0.5) or time.time() - begun > GIVE_UP:
            raise TimeoutError("not done after %d seconds" % (time.time() - begun))
        now = time.time()
        while not codex.said.empty():
            m = codex.said.get()
            if "id" in m and "method" in m:
                waiting[m["id"]] = now, m
                notes.append((now - begun, "asks", m))
            elif m.get("method") == "turn/completed":
                done[m["params"]["threadId"]] = now
                notes.append((now - begun, "is done", m["params"]["turn"].get("error")))
            elif m.get("method") in ("error", "warning"):
                notes.append((now - begun, m["method"], m["params"]))
        for name, (since, m) in list(waiting.items()):
            if now - since > (case.limit or 0) + 2:
                codex.answer(m)
                del waiting[name]
                notes.append((now - begun, "gets an answer", None))
        says = {a["project"]: a["state"] for a in feeder.poll(now)}
        asking = {m["params"]["threadId"] for _, m in waiting.values()}
        for thread, name in talks.items():
            really = "ask" if thread in asking else "ready" if thread in done else "run"
            looks.append(Look(now - begun, name, really, says.get(name)))
    return looks, notes + logged(home, begun)


def logged(home, begun):
    """The calls in the logs of Codex, as notes."""
    notes = []
    for folder, _, files in os.walk(os.path.join(home, "sessions")):
        for name in files:
            with open(os.path.join(folder, name)) as f:
                for entry in map(json.loads, f):
                    if "_call" in (entry["payload"].get("type") or ""):
                        notes.append((agents.parse_time(entry["timestamp"]) - int(begun), "logs", entry["payload"]))
    return notes


def mistakes(case, looks):
    """What Pipnik got wrong, in words. Or this, if Codex did not do what it was meant to."""
    found = []
    if any(look.really == "ask" for look in looks) != bool(case.limit):
        found.append("Codex waited for nobody" if case.limit else "Codex waited for somebody")
    for talk in sorted({look.talk for look in looks}):
        wrong, last = {}, None
        for look in (each for each in looks if each.talk == talk):
            if not last or look.really != last.really:
                last = look
            # It takes a while to be sure that something waits, and a moment to see that it no longer does.
            if look.says != look.really and look.at - last.at > (case.limit or 0 if look.really == "ask" else 3):
                wrong.setdefault((look.says, look.really), []).append(look.at)
        found += ["said %s instead of %s from %.1f to %.1f s" % (*what, at[0], at[-1]) for what, at in wrong.items()]
    return found


def stretches(looks, talk, which):
    """Such as "run 0.5-2.6  ask 3.1-14.0"."""
    found = []
    for look in (each for each in looks if each.talk == talk):
        state = getattr(look, which)
        if not found or found[-1][0] != state:
            found.append([state, look.at, look.at])
        found[-1][2] = look.at
    return "  ".join("%s %.1f-%.1f" % tuple(f) for f in found)


def report(case, played, verbose):
    """Prints how it went. Returns whether all was well."""
    looks, notes = [], []
    try:
        looks, notes = played.result()
        found = mistakes(case, looks)
    except Exception as exc:
        found = ["%s: %s" % (type(exc).__name__, exc)]
    print("%-6s %-16s %s" % ("WRONG" if found else "ok", case.name, case.about), flush=True)
    for problem in found:
        print("%24s%s" % ("", problem))
    if verbose:
        for talk in sorted({look.talk for look in looks}):
            print("  %s really  %s\n        says    %s" % (talk, stretches(looks, talk, "really"), stretches(looks, talk, "says")))
        for at, what, more in notes:
            print("  %5.1f %s %s" % (at, what, json.dumps(more)[:400] if more else ""))
    return not found


def main():
    if "--mcp-server" in sys.argv:
        return mcp_server()
    names = [c.name for c in CASES]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", metavar="NAME", help="which: " + ", ".join(names))
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    unknown = set(args.names) - set(names)
    if unknown:
        ap.error("no such situation: %s" % ", ".join(sorted(unknown)))
    if not programs.find("codex"):
        sys.exit("There is no Codex on this Mac.")
    # Those that take longest go first, so that the others can fill the gaps.
    cases = sorted((c for c in CASES if not args.names or c.name in args.names), key=lambda c: -(c.limit or 0))
    with ThreadPoolExecutor(AT_ONCE) as pool:
        try:
            played = [(case, pool.submit(play, case)) for case in cases]
            fine = sum([report(case, future, args.verbose) for case, future in played])
        except KeyboardInterrupt:
            STOP.set()
            pool.shutdown(cancel_futures=True)
            sys.exit(130)
    version = subprocess.run([programs.find("codex"), "--version"], capture_output=True, text=True).stdout.strip()
    print("\n%s: %d of %d understood" % (version, fine, len(cases)))
    return 0 if fine == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
