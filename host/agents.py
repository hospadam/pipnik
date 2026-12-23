"""Works out which Claude and Codex agents are running, waiting for you, or finished.

Claude  `claude agents --json`, the documented way to read session status from outside
        Claude Code. It covers terminal sessions, background agents, and apps that run
        Claude Code for you.
Codex   Its session logs under ~/.codex/sessions, and which commands it has running. There is no
        equivalent status command, and neither is documented, so a Codex update could break
        this half. scripts/codex.py shows whether one has.

Only status, folder names and times are used. Conversation text is never kept or sent.
"""

import calendar
import glob
import json
import mmap
import os
import re
import subprocess
import threading
import time

import programs
from companion import History
from focus import commands_of, folder_of, open_logs, processes, started_by

CLAUDE_RECHECK = 10  # seconds between checks when no session file has changed
CLAUDE_PATIENCE = 40  # seconds an answer may take; on a very busy Mac it can be more than ten
CODEX_QUIET = 60  # seconds without a word from a turn, and it is time to see whether its Codex still runs
CODEX_SILENT_LIMIT = 30 * 60  # where there is no telling, it is taken for dead after this long
CODEX_PATIENCE = 3  # seconds that a call may take on top of those it has, see Call
QUESTION_LIMIT = 60 * 60  # stop flagging an unanswered Codex question after this long
READY_LIMIT = 60 * 60  # likewise a finished Codex turn: its log never says the app was closed
MAX_ROWS = 5  # lines on the meter's running screen; MAX_JOBS in firmware/src/model.h
FIRST_READ_LIMIT = 64 * 1024 * 1024  # how far back to look for the current turn

APPROVAL = "needs approval"
QUESTION = "has a question"


def project_name(cwd):
    """Folder name for display: plain ASCII, short, and the repo rather than a worktree."""
    path = (cwd or "").split("/.claude/worktrees/")[0].rstrip("/")
    name = os.path.basename(path).encode("ascii", "ignore").decode().strip()
    return name[:27] or "agent"


# ---------------------------------------------------------------------------
# Claude
# ---------------------------------------------------------------------------


def parse_claude(sessions):
    """Turns `claude agents --json` entries into [{id, state, project, why}].

    An "idle" session may have finished its work or may never have been given any; see
    mark_ready.
    """
    found = []
    for s in sessions:
        if not isinstance(s, dict):
            continue
        status, state, why = s.get("status"), s.get("state"), s.get("waitingFor")
        agent = {
            "id": "claude:%s" % (s.get("sessionId") or s.get("id") or s.get("pid")),
            "project": project_name(s.get("cwd")),
            "pid": s.get("pid"),
        }
        # "dialog open" is a menu the user opened themselves, such as /model.
        if (status == "waiting" and why != "dialog open") or state == "blocked":
            agent["state"] = "ask"
            agent["why"] = QUESTION if why in ("input needed", None) else APPROVAL
        elif status == "busy" or state == "working":
            # Those that work in the background have a `state`, and are idle for a while in between.
            agent["state"] = "run"
        elif status == "idle":
            agent["state"] = "idle"
        else:
            continue
        found.append(agent)
    return found


def mark_ready(agents, worked):
    """Turns "idle" into "ready" for sessions seen working earlier, and drops the rest.

    `worked` holds the ids of those sessions and is updated in place. A session leaves it
    by closing; until then, each time it goes idle it is ready for another prompt.
    """
    ids = {a["id"] for a in agents}
    worked &= ids
    worked |= {a["id"] for a in agents if a["state"] != "idle"}
    return [
        dict(a, state="ready") if a["state"] == "idle" else a
        for a in agents
        if a["state"] != "idle" or a["id"] in worked
    ]


class ClaudeAgents:
    WAIT = 1  # seconds to wait for an answer before getting on with other things

    def __init__(self, sessions_dir=None):
        self.dir = sessions_dir or os.path.join(programs.folder("claude"), "sessions")
        self.signature = None
        self.next_check = 0.0
        self.worked = set()
        self.helpers = {}  # process id of each session: whether another session started it
        self.agents = None  # until it has answered for the first time
        self.error = None
        self.asking = None  # a `claude agents` that has yet to answer
        self.asked_at = 0.0

    def status_since(self, pid):
        """When a session's status last changed, from its own file; None if it does not say.

        That file is not documented, so this only improves on what the feeder saw itself:
        without it, an agent already busy when the feeder starts counts from that moment.
        """
        try:
            with open(os.path.join(self.dir, "%s.json" % pid)) as f:
                return float(json.load(f)["statusUpdatedAt"]) / 1000
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def changed(self):
        """True when a session file was touched. Used only as a cheap cue to ask again."""
        sig = []
        for path in glob.glob(os.path.join(self.dir, "*.json")):
            try:
                st = os.stat(path)
                sig.append((path, st.st_mtime_ns, st.st_size))
            except OSError:
                pass
        sig.sort()
        if sig == self.signature:
            return False
        self.signature = sig
        return True

    def poll(self, now):
        """The sessions as of the last answer from Claude, or None before the first. A slow answer
        holds nothing up: it is picked up by a later call, and until then the last one stands."""
        if not self.asking and (self.changed() or now >= self.next_check):
            self.next_check = now + CLAUDE_RECHECK
            self.ask(now)
        if self.asking:
            self.collect(now)
        if self.error:
            raise self.error  # until there is an answer again; the last may be out of date
        return self.agents

    def ask(self, now):
        binary = programs.find("claude")
        if not binary:
            self.agents, self.error = [], None
            return
        self.asked_at = now
        try:
            self.asking = subprocess.Popen(
                [binary, "agents", "--json"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                env=programs.environment(binary),
            )
        except OSError as exc:
            self.error = exc

    def collect(self, now):
        try:
            out, _ = self.asking.communicate(timeout=self.WAIT)
        except subprocess.TimeoutExpired:
            if now - self.asked_at >= CLAUDE_PATIENCE:
                self.give_up()
                self.error = TimeoutError("no answer in %d seconds" % CLAUDE_PATIENCE)
            return
        self.asking = None
        try:
            self.agents, self.error = self.understand(out), None
        except Exception as exc:
            self.error = exc

    def give_up(self):
        self.asking.kill()
        self.asking.stdout.close()
        try:
            self.asking.wait(1)
        except subprocess.TimeoutExpired:
            pass
        self.asking = None

    def understand(self, out):
        agents = mark_ready(self.without_helpers(parse_claude(json.loads(out))), self.worked)
        for agent in agents:
            if agent["state"] == "run":
                agent["began"] = self.status_since(agent["pid"])
            elif agent["state"] == "ask":
                agent["since"] = self.status_since(agent["pid"])
        return agents

    def without_helpers(self, agents):
        """Leaves out sessions that another session started, such as a plugin's reviewer.

        Like Codex's subagents, they are part of that one's work: you never prompt them.
        """
        pids = {a["pid"] for a in agents}
        if pids - set(self.helpers):
            table = processes()
            self.helpers = {pid: started_by(pid, pids, table) for pid in pids}
        return [a for a in agents if not self.helpers[a["pid"]]]


# ---------------------------------------------------------------------------
# Codex
# ---------------------------------------------------------------------------

# Only lines containing one of these are parsed; the rest of a log is skipped quickly.
MARKERS = (
    b'"task_started"',
    b'"task_complete"',
    b'"turn_aborted"',
    b'"turn_context"',
    b"_call",
    b'"item_completed"',
    b'"token_usage_record"',
    b'"role":"user"',
)


def parse_time(stamp):
    try:
        return calendar.timegm(time.strptime(stamp[:19], "%Y-%m-%dT%H:%M:%S"))
    except (TypeError, ValueError):
        return 0


def can_ask_user(turn_context):
    """Whether this turn's settings let Codex stop and ask the user for approval."""
    if turn_context.get("approvals_reviewer") not in (None, "user"):
        return False
    policy = turn_context.get("approval_policy")
    if isinstance(policy, dict):
        return any((policy.get("granular") or {}).values())
    return policy not in (None, "never")


# What the log calls some of the tools once they are done. It says so at once, long before there is a result.
DONE = {"exec_command": "CommandExecution", "apply_patch": "FileChange"}


def told(name, text):
    """What a call says about how it is to be done. A script does so in its first line, if at all; what is
    further down is for its commands."""
    if name == "exec":
        first = re.match(r"[ \t]*// @exec:(.*)", text)
        text = first.group(1) if first else ""
    try:
        said = json.loads(text)
    except ValueError:
        return {}
    return said if isinstance(said, dict) else {}


def steps_of(script):
    """The tools that a script uses, in the order of its text: [(which of DONE, or None, and whether it asks to
    leave the sandbox)]. That is no more than a hint: a script can do as it likes."""
    asks = re.compile(r"sandbox_permissions\W+require_escalated")
    parts = re.split(r"""\btools\s*(?:\.\s*|\[\s*["'])(\w+)""", script)
    steps = [(DONE.get(tool), tool == "exec_command" and bool(asks.search(rest)))
             for tool, rest in zip(parts[1::2], parts[2::2]) if tool != "update_plan"]  # which takes no time
    return steps or [(DONE["exec_command"], bool(asks.search(script)))]


class Call:
    """Something that the model has Codex do, and that has no result so far. It may be waiting for approval.

    The log does not say so. But Codex gives a command or a script a certain time to report back, if only to
    say that it is still at it, and stops that clock while it waits for you. So one that takes longer does
    wait, or a hook of yours takes its time, which can be seen: that has a process. One that asks to leave
    the sandbox is suspicious from the start. But if you have allowed the likes of it for good, it has a
    process as well, or the log says that it is done.
    """

    SCRIPTS = ("exec", "wait")  # these can run any number of commands
    COMMANDS = ("exec_command", "shell", "shell_command")  # these run side by side, anything else on its own
    STARTS = SCRIPTS + COMMANDS + ("write_stdin", "apply_patch")  # what a new process can be from, if only from a hook
    # Seconds until they have to report back, unless they are told otherwise. With the rest, there is no telling.
    TIME = {"exec": 30, "wait": 10, "exec_command": 10, "write_stdin": 10, "apply_patch": 10}
    LONGEST = 30  # for commands, whatever they are told

    def __init__(self, at, name, text):
        self.name, self.at = name, at
        self.since = None  # when its turn came, or when it was last known to get somewhere
        self.done = False  # its result can take longer: it comes after your hooks, and after those of earlier calls
        self.process = None  # id of the last one that has been seen of it
        self.seems = self.waits = False  # whether it waits for approval, at first glance and for sure
        said = told(name, text)
        self.steps = steps_of(text) if name == "exec" else []
        if name in self.COMMANDS:
            self.steps = [(None, said.get("sandbox_permissions") == "require_escalated")]
        self.time = self.TIME.get(name)
        if (name == "wait" and "cell_id" not in said) or (name == "write_stdin" and not said.get("chars")):
            self.time = None  # that is for subagents, in an older Codex, or for a look at how far a command is
        chosen = said.get("yield_time_ms")
        if self.time and isinstance(chosen, (int, float)):
            self.time = chosen / 1000 if name in self.SCRIPTS else min(chosen / 1000, self.LONGEST)

    @property
    def asks(self):
        """Whether what it is at now asks to leave the sandbox."""
        return bool(self.steps) and self.steps[0][1]

    def step_done(self, kind, at):
        """A script is done with one of its steps."""
        step = next((s for s in self.steps if s[0] == (kind if kind in DONE.values() else None)), None)
        if step:
            self.steps.remove(step)
        self.gets_on(at)

    def gets_on(self, at, process=None):
        """There is a sign of life, such as a new process."""
        self.process, self.seems, self.waits = process, False, False
        if self.since:
            self.since = max(self.since, at)

    def late(self, now, awake):
        """Whether it may be waiting. The Mac has been `awake` since then, and before that no clock ran."""
        if self.done or not self.since:
            return False
        took = now - max(self.since, awake)
        suspicious = self.asks and not self.process and took > CODEX_PATIENCE
        return self.waits or suspicious or (self.time is not None and took > self.time + CODEX_PATIENCE)

    def claim(self):
        """How likely a new process is to be from this call, compared to others at the same time."""
        return self.name not in ("apply_patch", "write_stdin"), not self.asks, self.name not in self.SCRIPTS, self.at


class CodexLog:
    """Follows one session log and tracks the state of its current turn."""

    def __init__(self, path):
        self.path = path
        self.offset = None
        self.mtime = 0.0
        self.running = False
        self.started_at = 0
        self.finished_at = 0  # when the last turn completed; 0 once the user moves on
        self.may_ask = False
        self.calls = {}  # call id -> Call; cleared by the call's result
        self.writes = False  # whether the model is still at the answer that the calls are from
        self.tells = True  # whether the log says when it is done with that. Not all providers let Codex know
        self.questions = {}  # call id -> asked at; those that Codex does not wait with. Cleared when the user next writes
        self.cwd = ""
        self.subagent = False
        self.one_shot = False  # `codex exec`, which exits when done and takes no more prompts
        self.open = None  # whether the Codex of this turn has it open, as far as that is known

    def read_meta(self, f):
        try:
            meta = json.loads(f.readline(4 * 1024 * 1024)).get("payload") or {}
        except ValueError:
            return
        self.cwd = meta.get("cwd") or ""
        self.subagent = isinstance(meta.get("source"), dict)
        self.one_shot = meta.get("source") == "exec"

    def current_turn_offset(self, f, size):
        """Start of the last turn, so that a very large log is not read from the top."""
        if not size:
            return 0
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            floor = max(0, size - FIRST_READ_LIMIT)
            at = m.rfind(b'"type":"task_started"', floor)
            return m.rfind(b"\n", 0, at if at >= 0 else floor) + 1

    def update(self, st):
        self.mtime = st.st_mtime
        with open(self.path, "rb") as f:
            if self.offset is None:
                self.read_meta(f)
                self.offset = self.current_turn_offset(f, st.st_size)
            f.seek(self.offset)
            for line in f:
                if not line.endswith(b"\n"):
                    break  # still being written; read it next time
                self.offset += len(line)
                if any(marker in line for marker in MARKERS):
                    try:
                        self.feed(json.loads(line))
                    except (ValueError, AttributeError, TypeError):
                        pass  # nothing that is known here

    def feed(self, entry):
        kind, p = entry.get("type"), entry.get("payload") or {}
        what, at = p.get("type") or "", parse_time(entry.get("timestamp"))
        if kind == "turn_context":
            self.may_ask = can_ask_user(p) and not self.one_shot  # for which there is nobody to answer
            self.cwd = p.get("cwd") or self.cwd
        elif kind == "event_msg" and what == "task_started":
            self.running = True
            self.started_at = at
            self.finished_at = 0
            self.open = None
            self.calls.clear()
            self.questions.clear()
        elif kind == "event_msg" and what in ("task_complete", "turn_aborted"):
            self.running = False
            self.finished_at = at if what == "task_complete" else 0
            self.calls.clear()
            if what == "turn_aborted":
                self.questions.clear()
        elif kind == "event_msg" and what == "item_completed":
            self.item_done(p.get("item") or {}, p.get("started_at_ms", at * 1000) / 1000, at)
        elif kind == "token_usage_record":
            self.writes, self.tells = False, True
            self.next_turns(at)
        elif kind == "response_item" and what in ("function_call", "custom_tool_call"):
            # Tools of MCP servers can have any name. They are in a namespace.
            name = "" if p.get("namespace") else p.get("name") or ""
            if name == "request_user_input_async":
                self.questions[p.get("call_id")] = at  # Codex carries on working meanwhile
            self.calls[p.get("call_id")] = Call(at, name, str(p.get("arguments") or p.get("input") or ""))
            self.writes = self.tells
            self.next_turns(at)
        elif kind == "response_item" and what in ("function_call_output", "custom_tool_call_output"):
            self.result(p.get("call_id"), at)
        elif kind == "response_item" and what == "message" and p.get("role") == "user":
            self.questions.clear()
            self.finished_at = 0

    def next_turns(self, at):
        """Starts the clocks of those calls whose turn it is. Codex does begin while the model is still writing.
        But there are no results before that is over, so nothing can be late."""
        ahead = [] if self.writes else [call for call in self.calls.values() if not call.done]
        for call in ahead:
            if call.name in Call.COMMANDS or call is ahead[0]:
                call.since = call.since or at
            if call.name not in Call.COMMANDS:
                break  # it has to be alone

    def item_done(self, item, began, at):
        """Codex is done with a call, or with a step of a script. Those have ids of their own."""
        call = self.calls.get(item.get("id"))
        if call:
            call.done, call.waits = True, False
            self.next_turns(at)
        elif str(item.get("id")).startswith("exec-"):
            script = next((c for c in self.calls.values() if c.name in Call.SCRIPTS), None)
            if script and (script.name == "wait" or began >= script.at):  # else it is from an earlier one
                script.step_done(item.get("type"), at)

    def result(self, call_id, at):
        if call_id not in self.calls:
            return
        if self.writes:
            self.writes = self.tells = False
        for earlier in list(self.calls):  # they come in the order of the calls
            del self.calls[earlier]
            if earlier == call_id:
                break
        self.next_turns(at)

    def alive(self, now):
        """Whether the turn is still going on. One that waits for you, or for a long command, logs
        nothing, but its Codex still has the log open."""
        if not self.running:
            return False
        quiet = now - self.mtime
        return quiet < CODEX_SILENT_LIMIT if self.open is None else self.open or quiet < CODEX_QUIET

    def agent(self, now):
        base = {
            "id": "codex:%s" % self.path,
            "project": project_name(self.cwd),
            "log": self.path,
            "folder": self.cwd,
            "began": self.started_at,
        }
        alive = self.alive(now)
        asks = [(at, QUESTION) for at in self.questions.values() if now - at < QUESTION_LIMIT]
        if alive:
            asks += [(call.at, QUESTION) for call in self.calls.values() if call.name == "request_user_input"]
            asks += [(call.since, APPROVAL) for call in self.calls.values() if call.waits]
        if asks:
            since, why = min(asks)
            return dict(base, state="ask", why=why, since=since)
        # A subagent works inside a turn that is already counted.
        if alive and not self.subagent:
            return dict(base, state="run")
        if now - self.finished_at < READY_LIMIT and not (self.subagent or self.one_shot):
            return dict(base, state="ready")
        return None


class CodexAgents:
    LOOK_AT_ALL = 20  # seconds between looks at every log there is
    LOOK_AT_PROCESSES = 1.5  # likewise at what Codex has started, for as long as something waits
    ASLEEP = 15  # seconds without a poll, and the Mac must have been

    def __init__(self, sessions_dir=None):
        self.dir = sessions_dir or os.path.join(programs.folder("codex"), "sessions")
        self.logs = {}
        self.next_look = 0.0
        self.open, self.open_at = {}, 0.0  # what open_logs() said, and when
        self.tried_at = 0.0  # when it was last asked, whether or not it answered
        self.owners = {}  # process id of a command -> (its Call, or None, and since when it runs)
        self.commands_at = 0.0
        self.polled_at = self.awake = 0.0  # `awake` is since when the Mac has been so

    def candidates(self, now):
        """Logs that may have been written to since the last check.

        There can be thousands, which takes too long to do every second. A new session's log is
        in the folder for its day, so usually it is enough to look there and at those already
        being followed. Only a session from an earlier day that is taken up again has to wait.
        """
        if now >= self.next_look:
            self.next_look = now + self.LOOK_AT_ALL
            return glob.glob(os.path.join(self.dir, "**", "*.jsonl"), recursive=True)
        today = os.path.join(self.dir, time.strftime("%Y/%m/%d", time.localtime(now)))
        return set(self.logs).union(glob.glob(os.path.join(today, "*.jsonl")))

    def look_at_open(self, now):
        self.tried_at = now
        try:
            self.open, self.open_at = open_logs(), now
        except (OSError, ValueError, subprocess.SubprocessError):
            pass  # what is known stands

    def holders(self, log):
        """The Codexes that may be at the turn of this log. One that was started after the turn is not: it has
        picked up a conversation that another left in the middle."""
        holders = self.open.get(os.path.basename(log.path), {})
        return [pid for pid, since in holders.items() if since <= log.started_at + 5]  # `ps` only tells whole seconds

    def look_after_quiet_turns(self, now):
        """Works out which turns are in the hands of a running Codex."""
        unsure = [log for log in self.logs.values() if log.running and (log.open is None or now - log.mtime >= CODEX_QUIET)]
        if unsure and now - self.tried_at >= CODEX_QUIET:
            self.look_at_open(now)
        for log in unsure:
            if self.holders(log):
                log.open = True
            elif self.open_at > log.mtime:
                log.open = False

    def look_after_calls(self, now):
        """Works out which calls wait for approval: those that take too long, with nothing going on for them."""
        late = [(log, call) for log in self.logs.values() if log.may_ask and log.alive(now)
                for call in log.calls.values() if call.late(now, self.awake)]
        if not late or (all(call.waits for _, call in late) and now - self.commands_at < self.LOOK_AT_PROCESSES):
            return
        if any(self.tried_at < call.at + 1 for _, call in late):
            self.look_at_open(now)
        codexes = {}  # process id -> its logs
        for log in self.logs.values():
            for codex in self.holders(log):
                codexes.setdefault(codex, []).append(log)
        try:
            running = commands_of(codexes) if codexes else {}
            commands = {pid: (codex, since) for codex, started in running.items() for pid, since in started.items()}
            self.find_owners(commands, codexes, now)
        except (OSError, ValueError, subprocess.SubprocessError):
            return  # better quiet than wrong
        self.commands_at = now
        for log, call in late:
            if call.process in commands and call.name not in Call.SCRIPTS:
                call.since = now  # it is still at it. With a script, something else may wait meanwhile
            holders = self.holders(log)
            there = any(codex in running for codex in holders)
            if holders and not there:
                log.open = False  # whoever was at it is gone
            # A command may have ended since the log was read. So it takes two looks to be sure.
            seems = there and call.late(now, self.awake)
            call.seems, call.waits = seems, seems and call.seems

    def find_owners(self, commands, codexes, now):
        """Works out which calls the new processes are from."""
        self.owners = {pid: (call, since) for pid, (call, since) in self.owners.items()
                       if pid in commands and abs(commands[pid][1] - since) < 3}  # else it is another by now
        for pid in commands.keys() - self.owners.keys():
            call, since = self.owner(pid, commands, codexes), commands[pid][1]
            if call:
                call.gets_on(since, pid)
            if call or since < now - 2:  # otherwise its call may be too new to have been read
                self.owners[pid] = call, since

    def owner(self, pid, commands, codexes):
        """The call that a process is most likely from, or None if it is older than all there are."""
        codex, since = commands[pid]
        calls = [(log, call) for log in codexes[codex] for call in log.calls.values()
                 if call.name in Call.STARTS and not call.done and call.at <= since
                 and (call.name in Call.SCRIPTS or call.process not in commands)]
        if calls and len(codexes[codex]) > 1:  # an app with several conversations
            folder = (folder_of(pid) or "") + "/"
            here = [(log, call) for log, call in calls if folder.startswith(os.path.realpath(log.cwd) + "/")]
            calls = here or [(log, call) for log, call in calls if not call.waits]
        return max((call for _, call in calls), key=Call.claim, default=None)

    def poll(self, now):
        if now - self.polled_at > self.ASLEEP and self.polled_at:
            self.awake = now
        self.polled_at = now
        if not self.tried_at:
            self.look_at_open(now)  # some may have been waiting for hours
        recent = {}
        for path in self.candidates(now):
            try:
                st = os.stat(path)
            except OSError:
                continue
            if now - st.st_mtime < max(CODEX_SILENT_LIMIT, QUESTION_LIMIT, READY_LIMIT) or os.path.basename(path) in self.open:
                recent[path] = st
        self.logs = {path: log for path, log in self.logs.items() if path in recent}
        for path, st in recent.items():
            log = self.logs.get(path)
            if log is None or st.st_size < (log.offset or 0):  # new, or written anew
                log = self.logs[path] = CodexLog(path)
            if log.offset is None or st.st_size != log.offset:
                log.update(st)
        self.look_after_quiet_turns(now)
        self.look_after_calls(now)
        return [agent for agent in (log.agent(now) for log in self.logs.values()) if agent]


# ---------------------------------------------------------------------------
# Both together
# ---------------------------------------------------------------------------


def list_jobs(by_provider, working_since):
    """Lines for the running screen, and how many agents did not fit on it.

    Running agents come first, then finished ones, each by name so that lines stay put.
    Agents of one account in the same project and state share a line, which says how long
    the longest-running of them has been at it.
    """
    lines = {}
    for index, agents in enumerate(by_provider):
        for a in agents:
            if a["state"] not in ("run", "ready"):
                continue
            ready = a["state"] == "ready"
            key = (ready, a["project"].lower(), a["project"], index)
            line = lines.setdefault(key, {"p": index, "j": a["project"], "n": 0, "f": int(ready), "s": 0})
            line["n"] += 1
            since = 0 if ready else working_since.get(a["id"], 0)
            if since and (not line["s"] or since < line["s"]):
                line["s"] = since
    ordered = [lines[key] for key in sorted(lines)]
    shown = ordered if len(ordered) <= MAX_ROWS else ordered[: MAX_ROWS - 1]
    return shown, sum(line["n"] for line in ordered[len(shown):])


def summarize(by_provider, first_seen, now, working_since=None):
    """Counts and lists running and ready agents, and picks which waiting one to show: the
    longest-waiting.

    `first_seen` remembers when each agent was first found waiting, for sources that do
    not say; it is updated in place. `working_since` says when each run started, by id.
    """
    running, ready, asks = [], [], []
    for index, agents in enumerate(by_provider):
        running.append(sum(1 for a in agents if a["state"] == "run"))
        ready.append(sum(1 for a in agents if a["state"] == "ready"))
        asks += [dict(a, provider=index) for a in agents if a["state"] == "ask"]
    ids = {a["id"] for a in asks}
    for gone in [k for k in first_seen if k not in ids]:
        del first_seen[gone]
    for a in asks:
        a["since"] = int(a.get("since") or first_seen.setdefault(a["id"], now))
    ask = asking = None
    if asks:
        asking = a = min(asks, key=lambda x: (x["since"], x["id"]))
        ask = {"p": a["provider"], "j": a["project"], "y": a["why"], "s": a["since"], "m": len(asks) - 1}
    jobs, more = list_jobs(by_provider, working_since or {})
    return {"running": running, "ready": ready, "jobs": jobs, "more": more, "ask": ask, "asking": asking}


class AgentWatcher:
    """Checks both sources about once a second in the background."""

    FORGIVE = 30  # seconds for which a source that fails keeps its last answer

    def __init__(self, log=lambda msg: None, history=None):
        self.history = history or History()
        claude = ClaudeAgents()
        claude.worked.update(self.history.seen)
        self.sources = [("claude", claude), ("codex", CodexAgents())]
        self.wanted = [0, 1]  # which of these to look at
        self.claude = claude
        self.log = log
        self.lock = threading.Lock()
        self.wake, self.waker = os.pipe()  # `wake` turns readable when something changes
        os.set_blocking(self.waker, False)
        self.first_seen = {}
        self.failing = set()
        self.good = {}  # source name -> (time, agents) of its last successful check
        self.latest = dict(summarize([[], []], {}, 0), companion=self.history.snapshot(time.time()))

    def check(self):
        now, results = time.time(), []
        for i, (name, source) in enumerate(self.sources):
            if i not in self.wanted:
                results.append([])
                continue
            try:
                found = source.poll(now)
                if found is not None:
                    self.good[name] = (now, found)
                self.failing.discard(name)
            except Exception as exc:
                if name not in self.failing:  # say it once, not every second
                    self.log("cannot read %s agent status: %s" % (name, exc))
                    self.failing.add(name)
            at, agents = self.good.get(name, (0, []))
            results.append(agents if now - at < self.FORGIVE else [])
        names = [name for i, (name, _) in enumerate(self.sources) if i in self.wanted]
        if all(name in self.good or name in self.failing for name in names):
            # Before that, agents would seem to be gone that just have not been heard of yet.
            self.history.record(results, now, self.claude.worked)
        summary = summarize(results, self.first_seen, now, self.history.working_since())
        summary["companion"] = self.history.snapshot(now)
        with self.lock:
            changed = summary != self.latest
            self.latest = summary
        if changed:
            try:
                os.write(self.waker, b"!")
            except BlockingIOError:
                pass  # plenty of wake-ups are waiting to be read already
        return summary

    def snapshot(self):
        with self.lock:
            return self.latest

    def start(self):
        def loop():
            while True:
                try:
                    self.check()
                except Exception as exc:  # such as a full disk; keep the meter going
                    self.log("agent check failed: %s" % exc)
                    time.sleep(10)
                time.sleep(1)

        threading.Thread(target=loop, daemon=True).start()
