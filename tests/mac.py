"""A Mac to try things out on, for the tests of what changes something on it."""

import os
import subprocess
import sys
import tempfile
import unittest

HOST = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))

# A stand-in that behaves like the real one, but for running anything, and notes what it was asked.
LAUNCHCTL = """
echo "$*" >> "$HOME/calls"
case "$1" in
bootstrap) touch "$HOME/loaded" ;;
bootout) rm "$HOME/loaded" 2>/dev/null ;;
print) [ -e "$HOME/loaded" ] && echo "	pid = 4711" ;;
esac
"""
CLAUDE = """
case "$1" in
--version) echo "2.1.355 (Claude Code)" ;;
agents) echo '[{"sessionId": "s", "pid": 1, "cwd": "/x/Secret", "status": "busy"}]' ;;
esac
"""


class Mac(unittest.TestCase):
    """It never touches this Mac's own installation. Everything happens in a home folder that is
    gone afterwards, with stand-ins for the programs that would change something or look at what
    is plugged in, which is nothing at all."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = os.path.realpath(tmp.name)
        self.settings = self.path(".claude/settings.json")
        self.program("launchctl", LAUNCHCTL)
        self.program("ioreg", "")
        self.program("claude", CLAUDE)
        self.program("codex", "exit 1")
        for used in (".claude/projects", ".codex/sessions"):
            os.makedirs(self.path(used))

    def path(self, *parts):
        return os.path.join(self.home, *parts)

    def read(self, *parts):
        with open(self.path(*parts), encoding="utf-8") as f:
            return f.read()

    def write(self, path, text):
        path = self.path(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def program(self, name, script):
        self.write("bin/" + name, "#!/bin/sh\n%s\n" % script)
        os.chmod(self.path("bin", name), 0o755)

    def pipnik(self, *args, program=os.path.join(HOST, "pipnik.py"), status=0, **variables):
        """Runs the command there, with nobody at the keyboard. Returns what it says."""
        env = dict({"HOME": self.home, "PATH": self.path("bin") + ":/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8",
                    "PYTHONDONTWRITEBYTECODE": "1"}, **variables)
        done = subprocess.run([sys.executable, program, *args], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=60)
        said = done.stdout.decode("utf-8")
        self.assertEqual(done.returncode, status, said)
        return said
