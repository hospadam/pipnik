#!/usr/bin/env python3
"""Tests for the `pipnik` command. Run with: python3 tests/test_command.py"""

import contextlib
import io
import json
import os
import sys
import time
import unittest
from unittest import mock

from mac import CLAUDE, HOST, Mac

sys.path.insert(0, HOST)
import pipnik
from version import VERSION


class Command(Mac):
    def saved(self, name):
        return json.loads(self.read(".local/state/pipnik/settings.json"))[name]

    def test_settings(self):
        self.assertIn("accounts    auto", self.pipnik("set"))
        self.assertEqual(self.pipnik("set", "name", "  Zoë the Great Cat"), "name is now Zo the Grea\n")
        self.assertEqual(self.saved("name"), "Zo the Grea")
        self.pipnik("set", "sounds", "on")
        self.assertIs(self.saved("sounds"), True)
        for args, says in ((("coat", "green"), "coat can be cloud"), (("coat", "gold"), "takes 12 badges, and there are 0"),
                           (("name", "🐱"), "no letters"), (("best", "x"), "number of floors"), (("sounds",), "what should it be"),
                           (("rotation", "0"), "not plugged in")):
            self.assertIn(says, self.pipnik("set", *args, status=1))
        self.assertIn("invalid choice", self.pipnik("set", "volume", "3", status=2))

    def test_a_meter_that_is_not_there(self):
        for args in (("party",), ("press",), ("demo", "ask"), ("shot", self.path("x.png")), ("flash", "--yes")):
            said = self.pipnik(*args, status=1)
            self.assertTrue(said.startswith("pipnik: ") and "plugged in" in said and said.count("\n") == 1, said)

    def test_status(self):
        self.write(self.path(".local/state/pipnik/claude.json"), json.dumps(
            {"five_hour": {"used_percentage": 12, "resets_at": 4e9}, "seven_day": None, "ts": int(time.time())}))
        got = json.loads(self.pipnik("status", "--json"))
        self.assertEqual([(a["name"], a["limits"], a["note"]) for a in got["accounts"]],
                         [("Claude", [{"window": "5 HR", "used": 12.0, "resets_at": 4000000000}], None), ("OpenAI", [], "can't reach Codex")])
        self.assertEqual([(a["account"], a["project"], a["state"]) for a in got["agents"]], [("Claude", "Secret", "run")])
        said = self.pipnik("status")
        self.assertRegex(said, r"Claude   5 HR    12 % used, resets in \d+ d")
        self.assertIn("Secret: running", said)
        # It only looks: what the companion gets out of it is up to the feeder.
        self.assertEqual(os.listdir(self.path(".local/state/pipnik")), ["claude.json"])

    def test_a_claude_that_takes_its_time(self):
        self.program("claude", CLAUDE.replace("agents)", "agents) sleep 1.5;"))
        self.assertIn("Secret: running", self.pipnik("status"))
        self.program("claude", "exit 1")
        said = self.pipnik("status")
        self.assertIn("claude does not say. To find out why: pipnik doctor", said)
        self.assertNotIn("none at work", said)
        self.program("claude", "echo '[]'")
        self.assertIn("none at work", self.pipnik("status"))

    def test_when_something_is_in_the_way(self):
        self.write(self.path(".local/state/pipnik"), "")  # a file, where a folder should be
        self.assertEqual(self.pipnik("set", "sounds", "on", status=1), "pipnik: %s: File exists\n" % self.path(".local/state/pipnik"))
        self.assertIn("Traceback", self.pipnik("set", "sounds", "on", "--verbose", status=1))
        with mock.patch.object(pipnik, "feeder_running", return_value=False), \
                mock.patch.object(pipnik, "run_forever", side_effect=OSError), mock.patch.object(sys, "argv", ["pipnik", "run"]):
            self.assertRaises(OSError, pipnik.main)  # the feeder's log is to have all of it

    def test_no_answer_is_no(self):
        for answers, agreed in ((["y"], True), ([""], True), (["n"], False), (EOFError, False)):
            with mock.patch.object(pipnik.sys, "stdin") as keyboard, mock.patch("builtins.print"), \
                    mock.patch("builtins.input", side_effect=answers):
                keyboard.isatty.return_value = True
                self.assertIs(pipnik.asker(False)("Sure?"), agreed)

    def test_not_for_the_whole_mac(self):
        said = io.StringIO()
        with mock.patch.object(pipnik.os, "getuid", return_value=0), mock.patch.object(sys, "argv", ["pipnik", "status"]), \
                contextlib.redirect_stderr(said):
            self.assertEqual(pipnik.main(), 1)
        self.assertIn("without sudo", said.getvalue())

    def test_the_doctor(self):
        self.pipnik("install", "--yes")
        said = self.pipnik("doctor", status=1)
        for line in ("✓ version 2.1.355, at ~/bin/claude", "✓ it says what its agents do (sessions open now: 1)",
                     "✓ its status line tells Pipnik the limits",
                     "✗ it does not tell its limits: codex app-server exited\n      See whether `codex` works in a terminal. Or leave",
                     "✓ version %s, in ~/.local/share/pipnik" % VERSION, "✓ it is running", "✗ the display is not plugged in",
                     "2 things to look at"):
            self.assertIn(line, said)
        # It is meant for bug reports, which anyone can read.
        for private in ("Secret", self.home, os.path.basename(self.home)):
            self.assertNotIn(private, said)
        self.program("codex", """[ "$1" = app-server ] && echo '{"id": 0}' && echo '{"id": 1, "error": {"message": "authentication required"}}'""")
        self.assertIn("limits: authentication required\n      Sign in: codex login. Or leave it out", self.pipnik("doctor", status=1))
        os.rmdir(self.path(".codex/sessions"))
        self.assertIn("· it has not been used here so far, so the display leaves it out", self.pipnik("doctor", status=1))

    def test_the_doctor_when_hardly_anything_is_right(self):
        self.program("claude", "echo '2.0.14 (Claude Code)'")
        said = self.pipnik("doctor", status=1)
        for line in ("✗ it is too old to say what its agents do\n      Update it to 2.1.145 or later",
                     "✗ its status line does not tell Pipnik the limits\n      To have it do so: pipnik install",
                     "✗ it is not installed\n      In the folder of the repository: ./install.sh"):
            self.assertIn(line, said)
        self.write(self.settings, "{oops")
        self.assertIn("✗ cannot make sense of ~/.claude/settings.json", self.pipnik("doctor", status=1))


if __name__ == "__main__":
    unittest.main()
