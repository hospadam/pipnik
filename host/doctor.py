"""Checks everything that has to work for the meter to show something, and says what to do about
what does not.

What it prints is meant to be pasted into a bug report, so there are no names of people or
projects in it.
"""

import json
import os
import platform
import re
import subprocess
import time

import installer
import limits
import programs
from device import Trouble, borrow, connect_once, started
from flasher import numbers
from installer import tilde
from version import VERSION

LISTS_AGENTS = "2.1.145"  # the first Claude Code that has `claude agents --json`...
SAYS_WHY = "2.1.162"  # ...and that says what an agent is waiting for


class Report:
    """Prints what is found as it is found, and counts the problems."""

    def __init__(self):
        self.problems = 0

    @staticmethod
    def say(what):
        print(what.replace(installer.HOME, "~"))  # which has the name of the user in it

    def about(self, what):
        self.say("\n%s" % what)

    def good(self, what):
        self.say("  ✓ %s" % what)

    def note(self, what):
        self.say("  · %s" % what)

    def bad(self, what, advice):
        self.problems += 1
        self.say("  ✗ %s\n      %s" % (what, advice))


def version_of(path):
    """What a program says to --version, such as "2.1.356"; "?" if that makes no sense."""
    try:
        out = subprocess.run(
            [path, "--version"], capture_output=True, timeout=30, env=programs.environment(path)
        ).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return "?"
    found = re.search(r"\d+\.\d+\.\d+\S*", out)
    return found.group(0) if found else "?"


def ago(seconds):
    for length, name in ((86400, "days"), (3600, "hours"), (60, "minutes")):
        if seconds >= 2 * length:
            return "%d %s ago" % (seconds // length, name)
    return "just now"


# ---------------------------------------------------------------------------
# What there is to check
# ---------------------------------------------------------------------------


def check_agents(report, path, version):
    if numbers(version) and numbers(version)[:3] < numbers(LISTS_AGENTS):
        return report.bad("it is too old to say what its agents do", "Update it to %s or later: claude update" % LISTS_AGENTS)
    try:
        done = subprocess.run(
            [path, "agents", "--json"], stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
            env=programs.environment(path),
        )
        count = len(json.loads(done.stdout))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        return report.bad("it does not say what its agents do", "See what `claude agents --json` prints")
    report.good("it says what its agents do (sessions open now: %d)" % count)
    if numbers(version) and numbers(version)[:3] < numbers(SAYS_WHY):
        report.note("from version %s on, it also says what an agent is waiting for" % SAYS_WHY)


def check_status_line(report, now):
    path = installer.settings_path()
    try:
        settings = installer.read_settings(path)
    except (OSError, ValueError) as exc:
        return report.bad("cannot make sense of %s" % tilde(path), str(exc))
    command = installer.status_line(settings)
    if installer.SCRIPT not in command:
        return report.bad("its status line does not tell Pipnik the limits", "To have it do so: pipnik install")
    if settings.get("disableAllHooks"):
        return report.bad("disableAllHooks in its settings switches the status line off too", "Remove that from %s" % tilde(path))
    report.good("its status line tells Pipnik the limits%s" % (", around the one you had" if installer.inside(command) else ""))
    account = limits.read_claude(now)
    if account["w"]:
        report.good("limits last heard of %s" % ago(now - account["ts"]))
    elif account["ts"] and now - account["ts"] >= limits.CLAUDE_MAX_AGE:
        report.bad("Claude limits are stale (last update %s)" % ago(now - account["ts"]),
                   "Open Claude Code and check /usage to refresh the limits.")
    elif os.path.exists(limits.CLAUDE_STATE):
        report.note("so far it has not had any limits to tell. Plans have them, API keys do not")
    else:
        report.note("it has not said anything yet. It does after its next answer in a terminal")


def check_claude(report, now):
    report.about("Claude Code")
    path = programs.find("claude")
    if not path:
        report.note("not found")
        return False
    version = version_of(path)
    report.good("version %s, at %s" % (version, tilde(path)))
    check_agents(report, path, version)
    check_status_line(report, now)
    return True


def check_codex(report, now):
    report.about("Codex")
    path = programs.find("codex")
    if not path:
        report.note("not found")
        return False
    report.good("version %s, at %s" % (version_of(path), tilde(path)))
    if not programs.used("codex"):
        report.note("it has not been used here so far, so the display leaves it out")
        return True
    try:
        account = limits.read_codex(path, now)
    except Exception as exc:
        advice = "Sign in: codex login" if "sign in" in limits.what_went_wrong(exc) else "See whether `codex` works in a terminal"
        report.bad("it does not tell its limits: %s" % limits.in_short(exc), advice + ". Or leave it out: pipnik set accounts claude")
    else:
        if account["w"]:
            report.good("it tells its limits")
        else:
            report.note("it has no limits to tell. Plans have them, API keys do not")
    return True


def installed_version():
    try:
        with open(os.path.join(installer.SHARE, "version.py")) as f:
            return re.search(r'^VERSION = "(.*)"', f.read(), re.M).group(1)
    except (OSError, AttributeError):
        return None


def check_program(report):
    report.about("The program that feeds the display")
    there = installed_version()
    if not there:
        return report.bad("it is not installed", "In the folder of the repository: ./install.sh")
    if there != VERSION:
        report.bad("version %s is installed, and this is %s" % (there, VERSION), "In the folder of the repository: ./install.sh")
    else:
        report.good("version %s, in %s" % (there, tilde(installer.SHARE)))
    if installer.running():
        report.good("it is running")
    else:
        report.bad("it is not running", "Start it with `pipnik install`; %s may say why it stopped" % tilde(installer.LOG))
    now, then = {name: os.environ.get(name) or None for name in programs.VARIABLES}, programs.installed_with()
    told = [name for name in now if now[name]]
    if told:
        report.note("where things are, it knows from you: %s" % ", ".join(told))
    other = [name for name in now if now[name] != then.get(name)]
    if other:
        report.bad("it goes by another %s than this terminal" % " and ".join(other), "For it to go by this one: pipnik install")


def check_meter(report, port=None):
    report.about("The display")
    loan = borrow()  # from the feeder, if it is running
    try:
        meter = connect_once(port)
    except Trouble as exc:
        words = str(exc)
        return report.bad(words, "Try another cable, and another port of the Mac" if "cable" in words else "It takes about a minute")
    finally:
        if loan:
            loan.close()
    meter.close()
    version = meter.info.get("fw") or "?"
    if numbers(version) == numbers(VERSION):
        report.good("version %s, at %s%s" % (version, meter.path, started(meter.info)))
    elif numbers(version) < numbers(VERSION):
        report.bad("its firmware is version %s, and this is %s" % (version, VERSION), "Update it: pipnik flash")
    else:
        report.bad("its firmware is newer (%s) than this program (%s)" % (version, VERSION),
                   "Update the program: git pull && ./install.sh in the folder of the repository")


def run(port=None):
    """Returns the number of problems."""
    report, now = Report(), int(time.time())
    print("Pipnik %s, macOS %s, %s, Python %s" % (
        VERSION, platform.mac_ver()[0], platform.machine(), platform.python_version()))
    found = [check_claude(report, now), check_codex(report, now)]
    if not any(found):
        report.bad("there is neither Claude Code nor Codex on this Mac", "The display shows what they are up to, so it needs one")
    check_program(report)
    if port or not programs.mac_only():
        check_meter(report, port)
    else:
        report.note("Mac-only mode is on")
    print("\n%s" % ("Everything is fine." if not report.problems else
                    "%d thing%s to look at." % (report.problems, "" if report.problems == 1 else "s")))
    return report.problems
