"""Finds Claude Code and Codex on this Mac, however they were installed, and where they keep things.

What runs in the background does not get the PATH of your shell. The installer passes on the
folders that matter, but those change: a new version of Node, for one, can take the programs
along to another folder. So when they are not on the PATH, this looks wherever installers are
known to put them, and in the end inside the desktop apps, which bring copies of their own.

Where all of that fails, a few variables can say where things are. Those that are set when Pipnik
is installed count from then on.
"""

import glob
import os
import plistlib
import re
import shutil
import time

FOLDERS = [
    "~/.local/bin",
    "/opt/homebrew/bin",
    "/usr/local/bin",
    "~/.claude/local",
    "~/.npm-global/bin",
    "~/.bun/bin",
    "~/.volta/bin",
    "~/Library/pnpm",
    "~/.asdf/shims",
    "~/.local/share/mise/shims",
    "~/.nvm/versions/node/*/bin",
    "~/Library/Application Support/fnm/node-versions/*/installation/bin",
    "~/.local/share/fnm/node-versions/*/installation/bin",
    "~/.nix-profile/bin",
    "/run/current-system/sw/bin",
    "/opt/local/bin",
]
INSIDE_APPS = {
    "claude": [
        "~/Library/Application Support/Claude/claude-code/*/*/claude.app/Contents/MacOS/claude",
        "~/Library/Application Support/Claude/claude-code-fixed/*/claude.app/Contents/MacOS/claude",
        "~/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude",
    ],
    "codex": [
        "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex",
        "/Applications/Codex.app/Contents/Resources/codex",
        "~/.vscode/extensions/openai.chatgpt-*/bin/*/codex",
    ],
}
SEARCH_AGAIN = 60  # seconds after finding nothing

VARIABLES = ("CLAUDE_BIN", "CODEX_BIN", "CLAUDE_CONFIG_DIR", "CODEX_HOME")
LABEL = "local.pipnik.feeder"
PLIST = os.path.expanduser("~/Library/LaunchAgents/%s.plist" % LABEL)  # what launchd runs, with these variables

# The folder that each keeps things in, what can move it, and what is in there once it has been used.
KEEPS = {"claude": ("~/.claude", "CLAUDE_CONFIG_DIR", "projects"), "codex": ("~/.codex", "CODEX_HOME", "sessions")}

found = {}  # name -> path
searched = {}  # name -> when that came to nothing


def installed_environment():
    """None means there is no readable installation to infer the display mode from."""
    try:
        with open(PLIST, "rb") as f:
            env = plistlib.load(f)["EnvironmentVariables"]
        return env if isinstance(env, dict) else None
    except (OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException):
        return None


def mac_only():
    return (installed_environment() or {}).get("PIPNIK_MAC_ONLY") == "1"


def installed_with():
    then = installed_environment() or {}
    return {name: then[name] for name in VARIABLES if then.get(name)}


def recall():
    """Restore custom paths without overwriting explicit shell choices."""
    env = installed_environment()
    for name in VARIABLES:
        if env and env.get(name):
            os.environ.setdefault(name, env[name])
    return env


def newest_first(paths):
    """Sorts by the numbers in the paths, so that v22.1 comes before v9.8."""
    return sorted(paths, key=lambda path: [int(n) for n in re.findall(r"\d+", path)], reverse=True)


def search(name):
    path = shutil.which(name)
    if path:
        return path
    for pattern in [os.path.join(folder, name) for folder in FOLDERS] + INSIDE_APPS.get(name, []):
        for path in newest_first(glob.glob(os.path.expanduser(pattern))):
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def find(name):
    """Path of "claude" or "codex", or None. CLAUDE_BIN and CODEX_BIN have the last word."""
    explicit = os.environ.get(name.upper() + "_BIN")
    if explicit:
        return explicit
    if name in found and os.access(found[name], os.X_OK):
        return found[name]
    found.pop(name, None)
    if time.time() - searched.get(name, 0) < SEARCH_AGAIN:
        return None
    path = search(name)
    if path:
        found[name] = path
    else:
        searched[name] = time.time()
    return path


def folder(name):
    """Where "claude" or "codex" keeps its settings and sessions."""
    usual, variable, _ = KEEPS[name]
    return os.environ.get(variable) or os.path.expanduser(usual)


def used(name):
    """Whether it is here and has been used. Only being here says little: desktop apps bring it along."""
    return bool(find(name)) and os.path.isdir(os.path.join(folder(name), KEEPS[name][2]))


def environment(path):
    """What to run the program at `path` with. One that came with npm is a script that needs
    `node`, which is usually right next to it."""
    folders = [os.path.dirname(path)] + os.environ.get("PATH", "").split(os.pathsep)
    folders += ["/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin"]
    return dict(os.environ, PATH=os.pathsep.join(dict.fromkeys(f for f in folders if f)))
