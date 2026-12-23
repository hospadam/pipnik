#!/usr/bin/env python3
"""Tests for programs.py. Run with: python3 tests/test_programs.py"""

import os
import plistlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import programs as P


class Finding(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        # Only what is in this folder can be found, whatever there is on this Mac.
        for change in (
            mock.patch.dict(os.environ, {"HOME": self.home, "PATH": self.home + "/path"}),
            mock.patch.object(P, "FOLDERS", [f for f in P.FOLDERS if f.startswith("~")]),
            mock.patch.object(P, "INSIDE_APPS", {k: [p for p in v if p.startswith("~")] for k, v in P.INSIDE_APPS.items()}),
            mock.patch.object(P, "found", {}),
            mock.patch.object(P, "searched", {}),
        ):
            change.start()
            self.addCleanup(change.stop)
        for name in P.VARIABLES:
            os.environ.pop(name, None)

    def put(self, path, mode=0o755):
        path = os.path.join(self.home, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(path, mode)
        return path

    def test_nothing_here(self):
        self.assertIsNone(P.find("claude"))
        self.put(".local/bin/claude", mode=0o644)  # not a program
        self.assertIsNone(P.search("claude"))

    def test_the_path_comes_first_and_an_app_last(self):
        in_app = self.put(".vscode/extensions/anthropic.claude-code-2.1.9/resources/native-binary/claude")
        self.assertEqual(P.search("claude"), in_app)
        known_place = self.put(".local/bin/claude")
        self.assertEqual(P.search("claude"), known_place)
        on_path = self.put("path/claude")
        self.assertEqual(P.search("claude"), on_path)

    def test_the_newest_of_several(self):
        self.put(".nvm/versions/node/v9.8.0/bin/codex")
        newest = self.put(".nvm/versions/node/v22.1.0/bin/codex")
        self.put(".nvm/versions/node/v18.20.4/bin/codex")
        self.assertEqual(P.search("codex"), newest)

    def test_your_own_choice_has_the_last_word(self):
        self.put("path/claude")
        with mock.patch.dict(os.environ, {"CLAUDE_BIN": "/x/claude"}):
            self.assertEqual(P.find("claude"), "/x/claude")

    def test_what_you_said_when_installing_still_counts(self):
        plist = os.path.join(self.home, "agent.plist")
        with mock.patch.object(P, "PLIST", plist):
            P.recall()  # not installed
            self.put("agent.plist")
            P.recall()  # nor is that a launch agent
            with open(plist, "wb") as f:
                plistlib.dump({"EnvironmentVariables": {"CODEX_HOME": "/then", "CODEX_BIN": "/then/codex", "PATH": "/then"}}, f)
            os.environ["CODEX_BIN"] = ""  # to forget it
            P.recall()
            self.assertEqual((P.folder("codex"), P.find("codex")), ("/then", None))
            self.assertEqual(os.environ["PATH"], self.home + "/path")

    def test_it_is_not_looked_for_every_second(self):
        with mock.patch.object(P, "search", side_effect=P.search) as search, mock.patch.object(P.time, "time") as clock:
            clock.return_value = 1000
            self.assertIsNone(P.find("claude"))
            path = self.put(".local/bin/claude")
            self.assertIsNone(P.find("claude"))
            self.assertEqual(search.call_count, 1)
            clock.return_value += P.SEARCH_AGAIN
            self.assertEqual([P.find("claude"), P.find("claude")], [path, path])
            self.assertEqual(search.call_count, 2)
            # An update moved it. That it was there a moment ago does not count against it.
            os.unlink(path)
            moved = self.put(".nvm/versions/node/v24.0.0/bin/claude")
            self.assertEqual(P.find("claude"), moved)

    def test_being_here_is_not_the_same_as_being_used(self):
        self.put(".vscode/extensions/openai.chatgpt-1.2/bin/macos-aarch64/codex")
        self.assertFalse(P.used("codex"))
        os.makedirs(os.path.join(self.home, ".codex", "sessions"))
        self.assertTrue(P.used("codex"))
        with mock.patch.dict(os.environ, {"CODEX_HOME": self.home + "/elsewhere"}):
            self.assertFalse(P.used("codex"))
        os.makedirs(os.path.join(self.home, ".claude", "projects"))  # left behind by one that is gone
        self.assertFalse(P.used("claude"))

    def test_a_script_finds_the_node_next_to_it(self):
        got = P.environment("/x/node/v22/bin/codex")["PATH"].split(":")
        self.assertEqual(got[:2], ["/x/node/v22/bin", self.home + "/path"])
        self.assertIn("/usr/bin", got)
        self.assertEqual(len(got), len(set(got)))


if __name__ == "__main__":
    unittest.main()
