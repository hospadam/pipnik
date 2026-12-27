"""Puts Pipnik on this Mac, and takes it off again.

The program is copied to ~/.local/share/pipnik, because macOS does not let what runs in the
background read files under ~/Documents without a privacy prompt. A launch agent starts it at
login. Claude Code's status line supplies usage after each answer. An existing status line keeps working.
"""

import glob
import json
import os
import plistlib
import re
import shlex
import shutil
import subprocess
import sys
import time

import programs
from device import STATE_DIR, Trouble
from programs import LABEL, PLIST

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser("~")
SHARE = os.path.join(HOME, ".local/share/pipnik")
STATE_LINK = os.path.join(SHARE, "state")  # see statusline.state_dir
MENU = os.path.join(HOME, "Applications/Pipnik.app")
COMMAND = os.path.join(HOME, ".local/bin/pipnik")
LOG = os.path.join(HOME, "Library/Logs/pipnik.log")
DOMAIN = "gui/%d" % os.getuid()


def tilde(path):
    """The path as a person would write it, which also keeps their name out of it."""
    return "~" + path[len(HOME):] if path == HOME or path.startswith(HOME + "/") else path


# ---------------------------------------------------------------------------
# The program
# ---------------------------------------------------------------------------


def python():
    """The Python to run with from now on, by a name that still works after an update of it."""

    bundled = os.path.join(SHARE, "runtime", "bin", "python3")
    if os.access(bundled, os.X_OK):
        return bundled

    def will_do(path):
        # Without Apple's developer tools, this is no Python but an offer to install them.
        if path == "/usr/bin/python3" and subprocess.run(["xcode-select", "-p"], capture_output=True).returncode:
            return False
        return subprocess.run([path, "-c", "import sys; sys.exit(sys.version_info < (3, 9))"]).returncode == 0

    names = ["/usr/bin/python3", "/opt/homebrew/bin/python3", "/usr/local/bin/python3"]
    return next((path for path in names if os.path.exists(path) and will_do(path)), sys.executable)


def copy_program():
    """Copies this program to where it runs from, unless this is the copy."""
    if os.path.realpath(HERE) != os.path.realpath(SHARE):
        os.makedirs(SHARE, exist_ok=True)
        names = [os.path.basename(path) for path in glob.glob(os.path.join(HERE, "*.py"))]
        for name in names:
            # In one step each, as the status line may be starting just now.
            shutil.copy(os.path.join(HERE, name), os.path.join(SHARE, name + ".new"))
            os.replace(os.path.join(SHARE, name + ".new"), os.path.join(SHARE, name))
        for path in glob.glob(os.path.join(SHARE, "*.py")):
            if os.path.basename(path) not in names:
                os.unlink(path)
    if not os.path.islink(STATE_LINK):
        os.symlink(os.path.abspath(STATE_DIR), STATE_LINK)
    os.makedirs(os.path.dirname(COMMAND), exist_ok=True)
    with open(COMMAND + ".new", "w") as f:
        f.write("#!/bin/sh\nexec %s %s \"$@\"\n" % (shlex.quote(python()), shlex.quote(SHARE + "/pipnik.py")))
    os.chmod(COMMAND + ".new", 0o755)
    os.replace(COMMAND + ".new", COMMAND)  # if that is a link to something else, only the link is gone


def service(mac_only=False):
    """The launch agent that keeps the feeder running."""
    folders = [os.path.dirname(shutil.which(name)) for name in ("claude", "codex", "node") if shutil.which(name)]
    folders += [os.path.dirname(COMMAND), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]
    environment = {name: os.environ[name] for name in programs.VARIABLES if os.environ.get(name)}
    if mac_only:
        environment["PIPNIK_MAC_ONLY"] = "1"
    environment["PATH"] = os.pathsep.join(dict.fromkeys(folders))
    return {
        "Label": LABEL,
        "ProgramArguments": [python(), SHARE + "/pipnik.py", "run"],
        "EnvironmentVariables": environment,
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 10,
        "ProcessType": "Background",
        "StandardOutPath": LOG,
        "StandardErrorPath": LOG,
    }


def launchctl(*args):
    """Returns (whether it worked, what it said)."""
    done = subprocess.run(["launchctl", *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return done.returncode == 0, done.stdout.decode("utf-8", "replace").strip()


def running():
    """Process id of the feeder that launchd keeps running, or None."""
    known, about = launchctl("print", "%s/%s" % (DOMAIN, LABEL))
    pid = [line.split("=")[1].strip() for line in about.splitlines() if line.strip().startswith("pid =")]
    return int(pid[0]) if known and pid else None


def stop():
    """Stops the feeder, and waits until launchd is done with it: until then, it takes no other."""
    launchctl("bootout", "%s/%s" % (DOMAIN, LABEL))
    end = time.time() + 10
    while launchctl("print", "%s/%s" % (DOMAIN, LABEL))[0] and time.time() < end:
        time.sleep(0.1)


def start(mac_only=False):
    """(Re)starts the feeder. Returns what went wrong, if anything did."""
    for folder in (PLIST, LOG):
        os.makedirs(os.path.dirname(folder), exist_ok=True)
    stop()
    with open(PLIST, "wb") as f:
        plistlib.dump(service(mac_only), f)
    for wait in (0, 0.5, 1):
        time.sleep(wait)
        worked, said = launchctl("bootstrap", DOMAIN, PLIST)
        if worked:
            return None
    return said or "launchctl does not say why"


# ---------------------------------------------------------------------------
# The status line of Claude Code
# ---------------------------------------------------------------------------

SCRIPT = "pipnik/statusline.py"
BACKUP = ".before-pipnik"  # added to the name of the settings file


def settings_path():
    return os.path.join(programs.folder("claude"), "settings.json")


def former_settings():
    """Those that Pipnik may be in from another time. CLAUDE_CONFIG_DIR can have been something else then."""
    now = os.path.realpath(settings_path())
    folders = programs.installed_with().get("CLAUDE_CONFIG_DIR"), os.path.join(HOME, ".claude")
    paths = [os.path.join(folder, "settings.json") for folder in folders if folder]
    return [path for path in dict.fromkeys(paths) if os.path.realpath(path) != now]


def read_settings(path):
    """The settings of Claude Code in this file. Raises ValueError if they make no sense."""
    try:
        with open(path, encoding="utf-8") as f:
            settings = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(settings, dict):
        raise ValueError("not a set of settings")
    return settings


def private(path, flags):
    """For open(): nobody else may read the new file, as settings can have keys in them."""
    return os.open(path, flags, 0o600)


def write_settings(path, settings, backup=False):
    """Replaces the settings in one step, and keeps a copy of what they were if it is to be a `backup`."""
    file = os.path.realpath(path)  # it may be a link into someone's dotfiles
    os.makedirs(os.path.dirname(file), exist_ok=True)
    before, indent, tmp = None, 2, file + ".tmp"
    if os.path.exists(file):
        with open(file, encoding="utf-8", newline="") as f:
            before = f.read()
        now = re.search(r"^[ \t]+", before, re.M)
        indent = now.group(0) if now else indent  # or every line of theirs would change
    with open(tmp, "w", encoding="utf-8", opener=private) as f:
        json.dump(settings, f, indent=indent, ensure_ascii=False)
        f.write("\n")
    if before is not None:
        shutil.copymode(file, tmp)
        if backup:
            with open(path + BACKUP, "w", encoding="utf-8", newline="", opener=private) as f:
                f.write(before)
    os.replace(tmp, file)


def status_line(settings):
    """The command of the present status line, or ""."""
    line = settings.get("statusLine")
    return str(line.get("command") or "") if isinstance(line, dict) else ""


def around(within, python):
    """The command of Pipnik's status line, which passes everything on to the one `within`, if there is one."""
    return "%s ~/.local/share/%s%s" % (shlex.quote(python), SCRIPT, " " + shlex.quote(within) if within else "")


def inside(command):
    """The status line within Pipnik's, "" if there is none, or None if `command` is not Pipnik's, or no longer
    as Pipnik wrote it."""
    try:
        python, _, *rest = shlex.split(command)
    except ValueError:
        return None
    return "".join(rest) if command == around("".join(rest), python) else None


def with_ours(settings):
    """The settings with Pipnik's status line, around the one that they have now."""
    before = status_line(settings)
    within = inside(before)
    if within is None:
        if SCRIPT in before:
            return settings  # somebody has added to it, which is for them to look after
        within = before
    line = settings.get("statusLine") if isinstance(settings.get("statusLine"), dict) else {}
    return dict(settings, statusLine=dict(line, type="command", command=around(within, python())))


def without_ours(settings):
    """The settings as they would be if Pipnik had never been there."""
    within = inside(status_line(settings))
    if within is None:
        return settings
    if within:
        return dict(settings, statusLine=dict(settings["statusLine"], command=within))
    return {key: value for key, value in settings.items() if key != "statusLine"}


# ---------------------------------------------------------------------------
# All of it
# ---------------------------------------------------------------------------


def on_path(folder):
    return folder in os.environ.get("PATH", "").split(os.pathsep)


def reason(exc):
    """What went wrong, without the path that OSError adds to it."""
    return getattr(exc, "strerror", None) or exc


def sentence(exc):
    return str(exc)[0].upper() + str(exc)[1:]


def join_status_line(sure):
    """Has Claude Code's status line tell Pipnik about the limits."""
    path = settings_path()
    try:
        settings = read_settings(path)
    except (OSError, ValueError) as exc:
        print("  Cannot make sense of %s: %s\n"
              "  Once that is repaired, `pipnik install` can have Claude Code tell its limits" % (tilde(path), reason(exc)))
        return False
    if with_ours(settings) == settings:
        print("  Claude Code's status line is set up")
        return True
    before = status_line(settings)
    question = "Claude Code can send usage updates to its status line after each answer.\n"
    if before and inside(before) is None:
        question += "You have one, which stays as it is. Let Pipnik listen in on it?"
    else:
        question += "Use Pipnik's? It shows the model and the limits."
    if sure(question):
        try:
            settings = read_settings(path)  # again: they may have changed before the answer came
            write_settings(path, with_ours(settings), backup=inside(status_line(settings)) is None)
            print("  Added to %s" % tilde(path))
            return True
        except (OSError, ValueError) as exc:
            print("  Cannot change %s: %s" % (tilde(path), reason(exc)))
    print("  Pipnik can still use Claude Code’s local usage cache. To do it by hand, put this in\n"
          "  %s:\n  \"statusLine\": %s" % (tilde(path), json.dumps(with_ours(settings)["statusLine"])))
    return False


def leave_status_line(path):
    """Takes Pipnik out of these settings of Claude Code. Returns whether it was in there. Raises Trouble if it
    has to stay: a status line whose script is gone would show nothing, not even what was there before Pipnik."""
    was_there = False
    try:
        settings = read_settings(path)
        if without_ours(settings) != settings:
            write_settings(path, without_ours(settings))
            was_there = True
        elif SCRIPT in status_line(settings):
            raise ValueError("somebody has added to it")
    except (OSError, ValueError) as exc:
        try:
            with open(path, "rb") as f:
                mentioned = SCRIPT.encode() in f.read()
        except OSError:
            mentioned = True  # for all that is known
        if mentioned:
            raise Trouble("cannot take Pipnik out of the status line in %s: %s" % (tilde(path), reason(exc)))
    if os.path.exists(path + BACKUP):
        os.unlink(path + BACKUP)
    return was_there


def install(sure, mac_only=False):
    """Starts the copied program and hooks it up. `sure` asks before anything is changed that is
    not Pipnik's own. Returns whether it runs."""
    former = former_settings()  # before start() forgets about them
    problem = start(mac_only=mac_only)
    if problem:
        print("  It could not be started: %s" % problem)
    else:
        print("  It runs now and starts at login; its log is %s" % tilde(LOG))
    if programs.find("claude"):
        join_status_line(sure)
    for path in former:
        try:
            if leave_status_line(path):
                print("  The status line in %s is as it was before" % tilde(path))
        except Trouble as exc:
            print("  %s" % sentence(exc))
    if not on_path(os.path.dirname(COMMAND)):
        print("  To use the `pipnik` command, add its folder to your PATH, such as with\n"
              "  echo 'export PATH=\"$HOME/.local/bin:$PATH\"' >> ~/.zshrc\n"
              "  and open a new terminal")
    return not problem


def our_menu():
    if os.path.islink(MENU):
        return False
    try:
        with open(os.path.join(MENU, "Contents/Info.plist"), "rb") as f:
            return plistlib.load(f).get("CFBundleIdentifier") == "local.pipnik.menu"
    except (OSError, plistlib.InvalidFileException, AttributeError):
        return False


def uninstall(everything=False):
    try:
        for path in [settings_path()] + former_settings():
            if leave_status_line(path):
                print("Claude Code's status line is as it was before")
    except Trouble as exc:
        raise Trouble("%s\n  So Pipnik stays. Repair that file, or take it out by hand, and uninstall again" % exc)
    stop()
    for path in (PLIST, COMMAND, LOG, os.path.join(STATE_DIR, "menu.json")):
        if os.path.exists(path):
            os.unlink(path)
    if our_menu():
        shutil.rmtree(MENU)
    shutil.rmtree(SHARE, ignore_errors=True)
    print("Pipnik is gone from this Mac")
    if everything:
        shutil.rmtree(STATE_DIR, ignore_errors=True)
    elif os.path.isdir(STATE_DIR):
        print("  except for your settings and what the companion has achieved, in case you change your mind.\n"
              "  To delete that too: rm -r %s" % tilde(STATE_DIR))
