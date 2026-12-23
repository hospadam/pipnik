"""Things about the Mac itself: which app an agent lives in, and whether anyone is there.

Nothing here needs a macOS privacy permission: it reads the process list, and brings an
app forward the same way clicking it in the Dock would.
"""

import os
import re
import subprocess
import time

# Seconds without keyboard, mouse or trackpad before...
BREAK = 5 * 60  # ...you get a welcome when you return
AWAY_AFTER = 15 * 60  # ...you count as away
GONE_AFTER = 2 * 3600  # ...the meter stops trying to catch your eye

CODEX = "codex"  # what the name of its program begins with, whoever installed it


def processes():
    """{pid: (parent pid, path of the program)}"""
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, timeout=5).stdout
    table = {}
    for line in out.decode("utf-8", "replace").splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3:
            table[int(parts[0])] = (int(parts[1]), parts[2])
    return table


def host_app(pid, table):
    """The app a process belongs to, such as a terminal: the nearest one above it. Claude Code and
    Python are packed like apps too, but have no window to show."""
    for _ in range(40):
        if pid not in table:
            return None
        pid, path = table[pid]
        bundle = re.match(r"(/.*?\.app)/", path)
        if bundle and not re.search(r"/claude\.app$|\.framework/", bundle.group(1)):
            return bundle.group(1)
    return None


def started_by(pid, others, table):
    """Whether any of the processes `others` is somewhere above `pid`."""
    for _ in range(40):
        pid = table.get(pid, (None,))[0]
        if pid is None or pid in others:
            return pid is not None
    return False


def agent_pid(agent, table):
    """The process that an agent runs in, or that shows it. For Codex, whichever has its session log open."""
    if agent.get("pid"):
        return agent["pid"]
    if not agent.get("log"):
        return None
    out = subprocess.run(["lsof", "-t", "--", agent["log"]], capture_output=True, timeout=5).stdout.split()
    pid = int(out[0]) if out else None
    # What you see in a terminal is only a window. One Codex in the background does the work for all of them,
    # and which of them it is for has to be guessed from the folder.
    if pid in table and "/app-server-daemon/" in table[pid][1]:
        terminals = {p: at.get("cwd") for p, at in open_files("-c", CODEX).items() if at.get("0", "").startswith("/dev/tty")}
        folder = os.path.realpath(agent.get("folder") or "")
        pid = min(terminals, key=lambda p: (terminals[p] != folder, p), default=pid)
    return pid


def seconds(elapsed):
    """What `ps` calls etime, such as "02:03" or "1-04:05:06"."""
    days, _, clock = elapsed.rpartition("-")
    total = 0
    for part in clock.split(":"):
        total = total * 60 + int(part)
    return int(days or 0) * 86400 + total


def open_logs():
    """The session logs that a Codex has open: {name of the file: {its process id: when it was started}}."""
    now, logs, pid = time.time(), {}, None
    out = subprocess.run(["lsof", "-nPw", "-c", CODEX, "-Fn"], capture_output=True, timeout=5).stdout
    for line in out.decode("utf-8", "replace").splitlines():
        if line.startswith("p"):
            pid = line[1:]
        elif line.startswith("n") and line.endswith(".jsonl"):
            logs.setdefault(os.path.basename(line), set()).add(pid)
    if not logs:
        return {}
    out = subprocess.run(["ps", "-o", "pid=,etime=", "-p", ",".join(set().union(*logs.values()))], capture_output=True, timeout=5).stdout
    started = {pid: now - seconds(elapsed) for pid, elapsed in (line.split() for line in out.decode().splitlines())}
    return {name: {int(pid): started[pid] for pid in pids if pid in started} for name, pids in logs.items()}


def commands_of(codexes):
    """What the processes `codexes` have running for their agents: {which of them: {process id: when it was started,
    in whole seconds}}. One that is gone is left out. Codex gives commands a session of their own, but not its
    helpers and MCP servers."""
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,etime=,stat="], capture_output=True, timeout=5).stdout
    now = int(time.time())  # `ps` leaves out the fractions before it subtracts
    table = [(int(pid), int(parent), elapsed, state) for pid, parent, elapsed, state in
             (line.split() for line in out.decode().splitlines()) if "Z" not in state]
    found = {pid: {} for pid, *_ in table if pid in codexes}
    for pid, parent, elapsed, state in table:
        if parent in found and "s" in state:
            found[parent][pid] = now - seconds(elapsed)
    return found


def open_files(*which):
    """The folder and the input of some processes: {process id: {"cwd": ..., "0": ...}}"""
    out = subprocess.run(["lsof", "-nPw", "-a", "-d", "cwd,0", "-Fn", *which], capture_output=True, timeout=5).stdout
    found, pid, what = {}, None, None
    for line in out.decode("utf-8", "replace").splitlines():
        if line.startswith("p"):
            pid = int(line[1:])
        elif line.startswith("f"):
            what = line[1:]
        elif line.startswith("n"):
            found.setdefault(pid, {})[what] = line[1:]
    return found


def folder_of(pid):
    """The folder that a process is in, or None."""
    return open_files("-p", str(pid)).get(pid, {}).get("cwd")


def open_agent(agent, dry_run=False):
    """Brings the app an agent is running in to the front. Returns its name, or None."""
    table = processes()
    pid = agent_pid(agent, table)
    app = host_app(pid, table) if pid else None
    if not app:
        return None
    if not dry_run:
        subprocess.run(["open", app], check=True, capture_output=True, timeout=10)
    return app.rsplit("/", 1)[-1][: -len(".app")]


def idle_seconds():
    """Time since the keyboard, mouse or trackpad was last used, or None if unknown."""
    try:
        out = subprocess.run(["ioreg", "-r", "-c", "IOHIDSystem", "-d", "1"], capture_output=True, timeout=5).stdout
        found = re.search(rb'"HIDIdleTime" = (\d+)', out)
        return int(found.group(1)) / 1e9 if found else None
    except (OSError, subprocess.SubprocessError):
        return None
