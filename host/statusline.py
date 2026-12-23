#!/usr/bin/env python3
"""Claude Code's status line, which is where it tells how much of a Claude plan is used.

Claude Code runs this after each answer and pipes it details of the session as JSON, among them
the plan's limits. This saves those where the feeder reads them, and then prints one line for
Claude Code to show: the model and the limits. If there was a status line before Pipnik came,
its command is this script's argument, and runs instead, with the same details to read.

It also runs when nothing was answered, such as when you change the mode of a session. One that has
been idle for hours then repeats what it heard back then. That must not replace what others have
heard since, so this keeps in mind what each session said last.

It reads no credentials and makes no network requests.
"""

import fcntl
import json
import os
import signal
import sys
import time


def state_dir():
    """Where Pipnik keeps things. That is settled when it is installed, which leaves a link to it: later on,
    XDG_STATE_HOME can be set in one terminal but not in another, and never is for the feeder."""
    try:
        return os.readlink(os.path.expanduser("~/.local/share/pipnik/state"))
    except OSError:  # it is not installed
        return os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "pipnik")


STATE_DIR = state_dir()
STATE = os.path.join(STATE_DIR, "claude.json")  # see limits.read_claude
WINDOWS = {"five_hour": "5h", "seven_day": "7d", "spend_limit": "spend"}
FORGET = 86400  # seconds after its reset
SESSIONS = 40  # to keep in mind


def lately(limit, now):
    """A limit from an earlier update. One that has been reset is left out of updates until it is
    used again; one that stays away for longer is no longer part of the plan."""
    return limit if limit and (limit.get("resets_at") or now) > now - FORGET else None


def older(limit, saved):
    """Whether a limit is from before the saved one. What is used only goes up until the reset.
    When it does go down, as with a bigger plan, it takes the session's next answer to tell."""
    if not saved:
        return False
    later = (limit.get("resets_at") or 0) - (saved.get("resets_at") or 0)
    if abs(later) > 60:  # it varies by a second or two
        return later < 0
    return (limit.get("used_percentage") or 0) < (saved.get("used_percentage") or 0)


def is_news(this, last, before):
    """Whether what a session says is from after what is saved, given what it said last, if anything."""
    if this["waited"] == 0:
        return False  # it has had no answer at all. After /clear, it has limits from the session before
    if last and (this["waited"] or 0) > (last["waited"] or 0):
        return bool(this["limits"])  # it has had an answer since
    said = last["limits"] if last else {}
    if all(limit == said.get(name) for name, limit in this["limits"].items()):
        return False
    return not any(older(limit, before.get(name)) for name, limit in this["limits"].items())


def to_save(session, before, now):
    """What there is to save after an update from Claude Code, or None."""
    who, told = str(session.get("session_id")), session.get("rate_limits") or {}
    this = {
        "limits": {name: told[name] for name in WINDOWS if isinstance(told.get(name), dict)},
        "waited": (session.get("cost") or {}).get("total_api_duration_ms"),  # for answers, up to now
    }
    sessions = dict(before.get("sessions") or {})
    last = sessions.pop(who, None)
    if this == last:
        return None
    sessions[who] = this
    state = dict(before, sessions=dict(list(sessions.items())[-SESSIONS:]))
    if is_news(this, last, before):
        state.pop("without", None)
        state.update({name: this["limits"].get(name) or lately(before.get(name), now) for name in WINDOWS}, ts=int(now))
    elif this["waited"] and not this["limits"] and not any(before.get(name) for name in WINDOWS):
        # No limits come before the first answer of a session, nor ever without a plan.
        state.update(ts=0, without=int(now))
    return state


def read():
    try:
        with open(STATE) as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    return state if isinstance(state, dict) else {}


def save(session, now):
    os.makedirs(STATE_DIR, exist_ok=True)
    folder = os.open(STATE_DIR, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)  # several sessions may do this at once
        try:
            state = to_save(session, read(), now)
        except Exception:  # whatever has been saved there: start over
            state = to_save(session, {}, now)
        if state:
            with open(STATE + ".tmp", "w") as f:
                json.dump(state, f)
            os.replace(STATE + ".tmp", STATE)  # in one step, as the feeder may be reading it
    finally:
        os.close(folder)


def time_left(seconds):
    if seconds < 60:
        return "<1m"
    if seconds >= 2 * 86400:
        return "%dd" % (seconds // 86400)
    if seconds >= 3600:
        return "%dh%dm" % (seconds // 3600, seconds % 3600 // 60)
    return "%dm" % (seconds // 60)


def line(session, now):
    parts = [(session.get("model") or {}).get("display_name")]
    for name, label in WINDOWS.items():
        limit = (session.get("rate_limits") or {}).get(name)
        if limit:
            resets = limit.get("resets_at")
            left = " (%s)" % time_left(int(resets - now)) if resets else ""
            parts.append("%s %d%%%s" % (label, (limit.get("used_percentage") or 0) + 0.5, left))
    return " · ".join(part for part in parts if part)


def become(command, details):
    """Runs `command` in place of this program, just as Claude Code would have."""
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        path = os.path.join(STATE_DIR, "input%d" % os.getpid())
        with open(path, "w+b") as f:
            os.unlink(path)  # it lives on until everyone has read it
            f.write(details)
            f.seek(0)
            os.dup2(f.fileno(), 0)
    except OSError:  # nowhere to put it: then as a child of this program
        import subprocess

        sys.exit(subprocess.run(command, shell=True, input=details).returncode)
    for ignored in (signal.SIGPIPE, signal.SIGXFSZ):  # by Python, and from then on by whatever it becomes
        signal.signal(ignored, signal.SIG_DFL)
    os.execl("/bin/sh", "sh", "-c", command)


def main():
    details = sys.stdin.buffer.read()
    session, now = {}, time.time()
    try:
        session = json.loads(details)
        save(session, now)
    except Exception:
        pass  # whatever the matter is, there has to be a status line
    if len(sys.argv) > 1:
        become(sys.argv[1], details)
    try:
        print(line(session, now))
    except Exception:
        print()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # whatever language the terminal is set to
    main()
