#!/usr/bin/env python3
"""The `pipnik` command. See `pipnik --help`.

It needs nothing but the Python that comes with Apple's developer tools: Pipnik uses only the
standard library.
"""

import argparse
import contextlib
import json
import os
import sys
import time

import demo
import device
import limits
import programs
from agents import CLAUDE_PATIENCE, AgentWatcher
from badges import BADGES, COATS
from companion import History, Settings, printable
from device import Trouble, borrow, connect_once, debug, feeder_running, screenshot
from feeder import CLAUDE, HISTORY, OPENAI, SETTINGS, Accounts, run_forever
from version import VERSION

# ---------------------------------------------------------------------------
# Talking to the meter
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def meter(port=None):
    """The meter, for as long as this lasts. `borrowed` says whether the feeder had it, which gets
    it back at the end."""
    loan = borrow()
    try:
        connection = connect_once(port)
        connection.borrowed = bool(loan)
        try:
            yield connection
        finally:
            connection.close()
    finally:
        if loan:
            loan.close()


def confirm(connection):
    """Closing the port discards anything still in flight, so wait for the meter to say that it
    has handled everything so far. Returns its state."""
    state = connection.hello()
    if not state:
        raise Trouble("the display has stopped answering")
    return state


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

ON_OFF = ("on", "off")
CHOICES = {  # what each setting can be, None for anything, and what it is about
    "name": (None, "what the companion is called"),
    "companion": (ON_OFF, "whether there is one"),
    "coat": ([name for name, _ in COATS], "what it wears; some coats take badges"),
    "look": (("rocket", "plain"), "the inside of a rocket (upright, with the companion), or plain screens"),
    "case": (ON_OFF, "whether the display is in its case, where its light has to be brighter"),
    "sounds": (ON_OFF, "whether the Mac purrs when an agent finishes and pings when one needs you"),
    "accounts": (("auto", "claude", "openai", "both"), "which to show; auto: those that you use on this Mac"),
}
BRIGHTNESS = ("bright", "medium", "low", "off")
ON_METER = {  # the same for what the meter keeps itself, by its name for it
    "rotation": ("rot", ("0", "1", "2", "3"), "which way up it is; 0 and 2 are upright"),
    "brightness": ("bl", BRIGHTNESS, "of the screen"),
    "best": ("best", None, "the best score in Tower"),
}


def shown(value):
    return {True: "on", False: "off"}.get(value, value)


def list_settings(port=None):
    saved = Settings(SETTINGS).get()
    row = "%-11s %-9s %s"
    for name, (choices, about) in CHOICES.items():
        print(row % (name, shown(saved[name]), about + (": " + ", ".join(choices) if choices else "")))
    if not port and programs.mac_only():
        return
    try:
        with meter(port) as m:
            state = m.info
    except Trouble as exc:
        print("\nThe display itself has some more: %s. But %s." % (", ".join(ON_METER), exc))
        return
    print()
    for name, (key, choices, about) in ON_METER.items():
        value = BRIGHTNESS[state[key]] if name == "brightness" else state[key]
        print(row % (name, value, about + (": " + ", ".join(choices) if choices else "")))


def on_mac(name, value):
    """What to save for a setting. Raises Trouble if it cannot be that."""
    if name == "name":
        text = printable(value, 11)
        if not text:
            raise Trouble("that name has no letters that the display can show")
        return text
    if name == "coat":
        have, takes = len(History(HISTORY).badges), dict(COATS)[value]
        if have < takes:
            raise Trouble("the %s coat takes %d badges, and there are %d so far" % (value, takes, have))
    return {"on": True, "off": False}.get(value, value)


def change(name, value, port=None):
    choices = (CHOICES.get(name) or ON_METER[name][1:])[0]
    if choices and value not in choices:
        raise Trouble("%s can be %s" % (name, ", ".join(choices)))
    if name in CHOICES:
        settings = Settings(SETTINGS)
        settings.set(**{name: on_mac(name, value)})  # the feeder notices by itself
        print("%s is now %s" % (name, shown(settings.get()[name])))
        return
    if not choices and not (value.isdigit() and int(value) < 256):
        raise Trouble("%s is a number of floors, 0 to start over" % name)
    key, number = ON_METER[name][0], choices.index(value) if choices else int(value)
    with meter(port) as m:
        m.send({"cmd": key, "v": number})
        if confirm(m).get(key) != number:
            raise Trouble("the display did not take that")
    print("%s is now %s" % (name, value))


# ---------------------------------------------------------------------------
# How things are
# ---------------------------------------------------------------------------


def duration(seconds):
    if seconds < 60:
        return "%d s" % max(0, seconds)
    if seconds < 3600:
        return "%d min" % (seconds // 60)
    if seconds < 86400:
        return "%d h %02d min" % (seconds // 3600, seconds % 3600 // 60)
    return "%d d %d h" % (seconds // 86400, seconds % 86400 // 3600)


def look_around(now):
    """The accounts and agents right now, without the help of the feeder and without telling the
    companion, which counts what the feeder sees."""
    history = History(HISTORY)
    history.path = None  # do not save what comes of this look
    watcher = AgentWatcher(debug, history)
    watcher.wanted = Accounts().shown(Settings(SETTINGS).get()["accounts"], [0, 0])
    watcher.claude.WAIT = CLAUDE_PATIENCE  # there is nothing else to do in the meantime
    watcher.check()
    if watcher.claude.asking:
        watcher.claude.give_up()
    accounts = []
    if CLAUDE in watcher.wanted:
        accounts.append(limits.read_claude(now))
    if OPENAI in watcher.wanted:
        try:
            codex = programs.find("codex")
            if not codex:
                raise FileNotFoundError
            accounts.append(limits.read_codex(codex, now))
        except Exception as exc:
            accounts.append({"n": "OpenAI", "w": [], "st": limits.what_went_wrong(exc)})
    agents, silent = [], []
    for i, account in enumerate(("Claude", "OpenAI")):
        name = watcher.sources[i][0]
        if i in watcher.wanted and name not in watcher.good:
            silent.append(name)
        for a in watcher.good.get(name, (0, []))[1]:
            since = a.get("since") or history.working_since().get(a["id"])
            agents.append({"account": account, "project": a["project"], "state": a["state"], "why": a.get("why"), "since": since})
    return accounts, agents, silent, history


def status(as_json):
    now = int(time.time())
    accounts, agents, silent, history = look_around(now)
    settings, companion = Settings(SETTINGS).get(), history.snapshot(now)
    if as_json:
        limits_of = lambda a: [{"window": w["l"], "used": w["u"], "resets_at": w["r"] or None} for w in a["w"]]
        print(json.dumps({
            "accounts": [{"name": a["n"], "plan": a.get("pl") or None, "limits": limits_of(a),
                          "note": (a.get("st") or "").replace("\n", " ") or None} for a in accounts],
            "agents": agents,
            "companion": {"name": settings["name"], "level": companion["b"]["l"], "badges": list(history.badges),
                          "runs": history.total},
        }, indent=2))
        return
    for a in accounts:
        for i, w in enumerate(a["w"] or [None]):
            name = a["n"] if i == 0 else ""
            if w is None:
                print("%-8s %s" % (name, a["st"].replace("\n", " ")))
            else:
                resets = ", resets in %s" % duration(w["r"] - now) if w["r"] > now else ""
                print("%-8s %-6s %3.0f %% used%s" % (name, w["l"], w["u"], resets))
    words = {"run": "running", "ready": "ready for another prompt"}
    order = {"ask": 0, "run": 1, "ready": 2}
    for i, a in enumerate(sorted(agents, key=lambda a: (order[a["state"]], a["project"].lower()))):
        since = " for " + duration(now - a["since"]) if a["since"] and a["state"] != "ready" else ""
        what = words.get(a["state"]) or a["why"]
        print("%-8s %s: %s%s" % ("" if i else "Agents", a["project"], what, since))
    for name in silent:
        print("%-8s %s does not say. To find out why: pipnik doctor" % ("" if agents else "Agents", name))
    if not agents and not silent:
        print("%-8s none at work" % "Agents")
    if settings["companion"]:
        print("%-8s level %d, %d %% of the way to the next, %d of %d badges"
              % (settings["name"][:8], companion["b"]["l"], companion["b"]["x"], len(history.badges), len(BADGES)))


# ---------------------------------------------------------------------------
# For the fun of it, and for trying things out
# ---------------------------------------------------------------------------


def made_up(scene, upright, cased):
    """What to send for one of the situations in demo.py, and how many seconds to wait after each
    line. The light is as bright in it as it always is."""
    now = int(time.time())
    steps = demo.tour(now, upright) if scene == "tour" else [(line, 0) for line in demo.scenes(now, upright)[scene]]
    for line, seconds in steps:
        if "sim" not in line:
            yield dict(line, k=line["k"] | 2) if cased and "k" in line else line, seconds


def show_demo(scene, seconds, port):
    with meter(port) as m:
        m.send({"cmd": "fresh", "home": True})
        upright = not (m.hello() or {}).get("rot", 0) % 2
        for line, wait in made_up(scene, upright, Settings(SETTINGS).get()["case"]):
            m.send(line)
            time.sleep(wait)
        confirm(m)
        if m.borrowed and scene != "tour":  # or else nothing takes its place
            time.sleep(seconds)


def take_picture(path, scale, port):
    with meter(port) as m:
        width, height = screenshot(m, path, scale)
    print("saved %s (%d x %d)" % (path, width * scale, height * scale))


# ---------------------------------------------------------------------------
# The command line
# ---------------------------------------------------------------------------


def asker(yes):
    """Something to ask questions with. Says yes to all of them if `yes`."""

    def sure(question, default=True):
        print("\n  " + question.replace("\n", "\n  "))
        if yes:
            return True
        if not sys.stdin.isatty():
            print("  (Nobody is there to answer, so no. To agree to everything: --yes)")
            return False
        try:
            answer = input("  %s " % ("[Y/n]" if default else "[y/N]")).strip().lower()
        except EOFError:  # Ctrl-D
            print()
            return False
        return answer in ("y", "yes") if answer else default

    return sure


def install(args):
    import flasher
    import installer

    sure = asker(args.yes)
    print("Pipnik %s" % VERSION)
    installer.copy_program()
    print("\nThe program is in %s" % installer.tilde(installer.SHARE))
    if programs.mac_only() and not (args.port or args.board or args.build):
        print("Keeping Mac-only mode")
        return 0 if installer.install(sure, mac_only=True) else 1
    # The board first: the feeder only keeps an eye on boards that have been a meter before.
    runs_pipnik = False
    try:
        print("\nThe board")
        runs_pipnik = flasher.flash(sure, args.port, from_source=args.build, only_if_older=True, target=args.board)
    except Trouble as exc:
        print("  %s" % installer.sentence(exc))
    print("\nThe Mac")
    works = installer.install(sure)
    print()
    if not runs_pipnik:
        print("The board still needs the firmware. To put it there: pipnik flash")
    print("Whenever something seems to be wrong: pipnik doctor")
    return 0 if works else 1


def uninstall(args):
    import installer

    installer.uninstall(args.everything)


def flash(args):
    import flasher

    done = flasher.flash(asker(args.yes), args.port, args.file, args.build, target=args.board)
    return 0 if done else 1


def doctor(args):
    from doctor import run

    return 1 if run(args.port) else 0


def feed(args):
    if feeder_running():
        raise Trouble("it is running already, and two would fight over the display")
    run_forever(args.port)


def set_(args):
    if args.name is None:
        return list_settings(args.port)
    if args.value is None:
        raise Trouble("%s: what should it be? `pipnik set` lists what there is" % args.name)
    return change(args.name, args.value, args.port)


def party(args):
    with meter(args.port) as m:
        m.send({"cmd": "party", "v": printable(args.text, 31)})
        confirm(m)


def press(args):
    with meter(args.port) as m:
        m.send({"cmd": "press", "v": args.how})
        confirm(m)


def parser():
    from flasher import TARGETS

    ap = argparse.ArgumentParser(
        prog="pipnik", formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Pipnik shows on your desk how much is left of your Claude and OpenAI plans,\n"
                    "and what your agents are up to.",
        epilog="More about each: pipnik COMMAND --help")
    ap.add_argument("--version", action="version", version="pipnik " + VERSION)
    # Not in the list of options, as it is rarely needed: the meter is found by its USB id.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--port", help="serial port of the display, if it is not found by itself")
    common.add_argument("-v", "--verbose", action="store_true", help="say what goes on")
    commands = ap.add_subparsers(title="commands", metavar="COMMAND", dest="command", required=True)

    def add(name, do, about, **more):
        command = commands.add_parser(name, help=about, description=about[0].upper() + about[1:] + ".", parents=[common], **more)
        command.set_defaults(do=do)
        return command

    c = add("status", lambda args: status(args.json), "the limits, the agents and the companion, right here")
    c.add_argument("--json", action="store_true", help="for other programs to read")
    c = add("set", set_, "lists the settings, or changes one")
    c.add_argument("name", nargs="?", choices=list(CHOICES) + list(ON_METER), metavar="NAME", help="which one")
    c.add_argument("value", nargs="?", metavar="VALUE", help="what it should be")
    c = add("party", party, "sets off fireworks on the display")
    c.add_argument("text", nargs="?", default="Hooray!", metavar="TEXT", help="what for, such as \"Shipped!\"")
    c = add("demo", lambda args: show_demo(args.scene, args.seconds, args.port), "shows a made-up situation on the display",
            epilog="The scenes: " + ", ".join(demo.names()))
    c.add_argument("scene", choices=demo.names(), metavar="SCENE", help="which one, from the list below")
    c.add_argument("--for", dest="seconds", type=float, default=10, metavar="SECONDS", help="how long (default: 10); the tour takes a minute")
    c = add("press", press, "acts as if the button had been pressed")
    c.add_argument("how", nargs="?", choices=["tap", "double", "hold"], default="tap")
    c = add("shot", lambda args: take_picture(args.file, max(1, args.scale), args.port), "saves a picture of what the display shows")
    c.add_argument("file", metavar="FILE.png")
    c.add_argument("--scale", type=int, default=1, help="how many times as large")
    add("doctor", doctor, "checks that everything works, and says what to do if not")
    c = add("flash", flash, "puts the firmware on the board")
    c.add_argument("file", nargs="?", metavar="FILE.bin", help="this one, rather than the released one")
    c.add_argument("--board", choices=TARGETS,
                   help="board model (detected on Pipnik, otherwise waveshare)")
    c.add_argument("--build", action="store_true", help="build it from source, which takes PlatformIO")
    c.add_argument("--yes", action="store_true", help="do not ask anything")
    c = add("install", install, "puts Pipnik on this Mac, or repairs that")
    c.add_argument("--board", choices=TARGETS,
                   help="board model (detected on Pipnik, otherwise waveshare)")
    c.add_argument("--build", action="store_true", help="build the firmware from source, which takes PlatformIO")
    c.add_argument("--yes", action="store_true", help="do not ask anything")
    c = add("uninstall", uninstall, "takes Pipnik off this Mac")
    c.add_argument("--everything", action="store_true", help="also what the companion has achieved")
    add("run", feed, "feeds the display until stopped, which normally happens in the background")
    return ap


def main():
    args = parser().parse_args()
    device.verbose = args.verbose
    try:
        if os.getuid() == 0:
            raise Trouble("run this as yourself, without sudo. Pipnik is for one user, not for the whole Mac")
        return args.do(args) or 0
    except Trouble as exc:
        print("pipnik: %s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:  # such as a folder that belongs to somebody else
        if args.verbose or args.command == "run":  # the feeder's log is to have the whole story
            raise
        print("pipnik: %s" % (": ".join(str(part) for part in (exc.filename, exc.strerror) if part) or exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130  # what a shell makes of it too


if __name__ == "__main__":
    programs.recall()
    sys.exit(main())
