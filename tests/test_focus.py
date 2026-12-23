#!/usr/bin/env python3
"""Tests for focus.py. Run with: python3 tests/test_focus.py"""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import focus

TABLE = {
    1: (0, "/sbin/launchd"),
    10: (1, "/Applications/Ghostty.app/Contents/MacOS/ghostty"),
    11: (10, "/usr/bin/login"),
    12: (11, "-zsh"),
    13: (12, "claude"),
    14: (12, "/opt/homebrew/Frameworks/Python.framework/Versions/3.15/Resources/Python.app/Contents/MacOS/Python"),
    15: (14, "claude"),
    20: (1, "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"),
    30: (1, "tmux"),
    31: (30, "claude"),
    40: (41, "a"),
    41: (40, "b"),
    50: (1, "/Applications/Claude.app/Contents/MacOS/Claude"),
    51: (50, "/Applications/Claude.app/Contents/Helpers/disclaimer"),
    52: (51, "/Users/x/Library/Application Support/Claude/claude-code/2.1.9/ab/claude.app/Contents/MacOS/claude"),
    60: (1, "/Users/x/.codex/packages/app-server-daemon/releases/0.179.0/bin/codex"),
    61: (12, "codex"),
    62: (31, "codex"),
}


class HostApp(unittest.TestCase):
    def test_nearest_app_above(self):
        self.assertEqual(focus.host_app(13, TABLE), "/Applications/Ghostty.app")
        self.assertEqual(focus.host_app(20, TABLE), "/Applications/ChatGPT.app")  # not the app inside it
        self.assertEqual(focus.host_app(52, TABLE), "/Applications/Claude.app")  # not Claude Code itself
        self.assertEqual(focus.host_app(15, TABLE), "/Applications/Ghostty.app")  # nor the Python that started it

    def test_no_app(self):
        for pid in (31, 40, 999):  # under tmux, a loop, gone
            self.assertIsNone(focus.host_app(pid, TABLE))

    def test_started_by(self):
        self.assertTrue(focus.started_by(13, {10, 99}, TABLE))
        for pid, others in ((13, {13, 20}), (10, {13}), (40, {99}), (999, {10}), (None, {10})):
            self.assertFalse(focus.started_by(pid, others, TABLE), pid)

    def test_opening(self):
        with mock.patch.object(focus, "processes", return_value=TABLE), mock.patch.object(focus.subprocess, "run") as run:
            self.assertEqual(focus.open_agent({"pid": 13}, dry_run=True), "Ghostty")
            self.assertEqual(focus.open_agent({"pid": 31}), None)
            run.assert_not_called()
            self.assertEqual(focus.open_agent({"pid": 13}), "Ghostty")
            self.assertEqual(run.call_args[0][0], ["open", "/Applications/Ghostty.app"])


    def test_codex_in_a_terminal_is_found_by_its_folder(self):
        agent = {"log": "/x/rollout-a.jsonl", "folder": "/x/Repo"}
        files = {
            20: {"cwd": "/x/Repo", "0": "pipe"},  # an app that has the same folder open
            60: {"cwd": "/x/Repo", "0": "/dev/null"},
            61: {"cwd": "/x/Other", "0": "/dev/ttys001"},
            62: {"cwd": "/x/Repo", "0": "/dev/ttys002"},
        }
        with mock.patch.object(focus, "open_files", side_effect=lambda *which: files), mock.patch.object(focus.subprocess, "run") as run:
            run.return_value.stdout = b"20\n"
            self.assertEqual(focus.agent_pid(agent, TABLE), 20)
            run.return_value.stdout = b"60\n"
            self.assertEqual(focus.agent_pid(agent, TABLE), 62)
            self.assertEqual(focus.agent_pid({"log": "/x/rollout-b.jsonl", "folder": "/x/Gone"}, TABLE), 61)  # any is better than none
            files.clear()
            self.assertEqual(focus.agent_pid(agent, TABLE), 60)


class RealMac(unittest.TestCase):
    """These look at the machine they run on."""

    def start(self, *command, **how):
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, **how)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        return process.pid

    def test_process_list(self):
        table = focus.processes()
        self.assertEqual(table[os.getpid()][0], os.getppid())

    def test_codex_process_is_found_by_its_open_log(self):
        with tempfile.NamedTemporaryFile(suffix=" log.jsonl") as f:
            holder = subprocess.Popen(["tail", "-f", f.name], stdout=subprocess.DEVNULL)
            try:
                deadline, found = 50, set()
                while holder.pid not in found and deadline:
                    deadline -= 1
                    out = subprocess.run(["lsof", "-t", "--", f.name], capture_output=True).stdout
                    found = {int(p) for p in out.split()}
                self.assertIn(holder.pid, found)
                self.assertIn(focus.agent_pid({"log": f.name}, {}), found)
            finally:
                holder.kill()
                holder.wait()
        self.assertIsNone(focus.agent_pid({"log": f.name}, {}))

    def test_logs_that_a_codex_has_open(self):
        with tempfile.NamedTemporaryFile(prefix="rollout-", suffix=".jsonl") as f, mock.patch.object(focus, "CODEX", "tail"):
            name = os.path.basename(f.name)
            holders = [subprocess.Popen(["tail", "-f", f.name], stdout=subprocess.DEVNULL) for _ in range(2)]
            try:
                end = time.time() + 10
                while len(focus.open_logs().get(name, ())) < 2 and time.time() < end:
                    time.sleep(0.02)
                found = focus.open_logs()[name]
                self.assertEqual(set(found), {holder.pid for holder in holders})
                for since in found.values():
                    self.assertAlmostEqual(since, time.time(), delta=15)
            finally:
                for holder in holders:
                    holder.kill()
                    holder.wait()
            self.assertNotIn(name, focus.open_logs())
        self.assertEqual([focus.seconds(t) for t in ("00:07", "02:03", "04:05:06", "12-04:05:06")], [7, 123, 14706, 1051506])

    def test_commands_are_told_from_helpers(self):
        before = time.time()
        command, helper = self.start("sleep", "60", start_new_session=True), self.start("sleep", "60")
        found = focus.commands_of({os.getpid(), 1})
        self.assertIn(command, found[os.getpid()])
        self.assertNotIn(helper, found[os.getpid()])
        self.assertNotIn(command, found[1])
        self.assertAlmostEqual(found[os.getpid()][command], before, delta=3)

    def test_a_codex_that_is_gone_has_no_commands(self):
        gone = subprocess.Popen(["true"])
        time.sleep(0.1)
        dead = subprocess.Popen(["true"], start_new_session=True)  # but not buried, as nobody has asked how it went
        try:
            end = time.time() + 10
            while focus.commands_of({gone.pid}) and time.time() < end:
                time.sleep(0.02)
            self.assertEqual(focus.commands_of({gone.pid, 99999999}), {})
            while focus.commands_of({os.getpid()})[os.getpid()] and time.time() < end:
                time.sleep(0.02)
            self.assertNotIn(dead.pid, focus.commands_of({os.getpid()})[os.getpid()])
        finally:
            gone.wait()
            dead.wait()

    def test_folder_of_a_process(self):
        with tempfile.TemporaryDirectory() as folder:
            pid = self.start("sleep", "60", cwd=folder)
            self.assertEqual(focus.folder_of(pid), os.path.realpath(folder))
            self.assertEqual(focus.open_files("-p", str(pid))[pid]["0"], "/dev/null")
        self.assertIsNone(focus.folder_of(99999999))

    def test_idle_time(self):
        self.assertGreaterEqual(focus.idle_seconds(), 0)


if __name__ == "__main__":
    unittest.main()
