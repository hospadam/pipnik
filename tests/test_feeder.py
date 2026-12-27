#!/usr/bin/env python3
"""Tests for feeder.py and sounds.py. Run with: python3 tests/test_feeder.py"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import feeder as F
import sounds

NOW = 1_800_000_000
CLAUDE = {"n": "Claude", "c": "D97757", "ts": NOW, "w": [{"l": "WEEK", "u": 10, "r": NOW + 9999, "d": 10080}]}
OPENAI = dict(CLAUDE, n="OpenAI", c="10A37F")


def agent(name, state="run", **more):
    return dict({"id": name, "state": state, "project": name.title(), "began": NOW - 60}, **more)


class Source:
    """Stands in for one that looks at real agents."""

    def __init__(self, *agents):
        self.agents, self.polled = list(agents), 0

    def poll(self, now):
        self.polled += 1
        return self.agents


class Case(unittest.TestCase):
    """With a feeder that sees nothing of this Mac, and keeps everything in a folder that is
    gone after the test."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.used = {"claude", "codex"}
        self.sent, self.played, self.opened = [], [], []
        self.change(F, **{name: os.path.join(tmp.name, name) for name in ("HISTORY", "SETTINGS", "PACE")})
        self.change(F, play=self.played.append, idle_seconds=lambda: 0,
                    open_agent=lambda agent, dry: self.opened.append((agent["id"], dry)) or "T3 Code (Nightly)")
        self.change(F.programs, used=self.used.__contains__)
        self.feeder = F.Feeder()
        self.claude, self.codex = Source(), Source()
        self.feeder.agents.sources = [("claude", self.claude), ("codex", self.codex)]
        self.feeder.claude = SimpleNamespace(snapshot=lambda: dict(CLAUDE), maybe_poll=mock.Mock())
        self.feeder.codex = SimpleNamespace(snapshot=lambda: dict(OPENAI), maybe_poll=mock.Mock())
        self.history = self.feeder.agents.history

    def change(self, where, **what):
        for name, value in what.items():
            patch = mock.patch.object(where, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def message(self, now=NOW):
        """What the meter gets, after a look at the agents."""
        self.change(F.time, time=lambda: now)
        self.feeder.agents.check()
        self.feeder.choose_accounts()
        return self.feeder.message(now)

    def press(self, *lines):
        """Has the meter say these. Returns what it is told in return."""
        del self.sent[:]
        for line in lines:
            self.feeder.handle(line if isinstance(line, str) else json.dumps(line), SimpleNamespace(send=self.sent.append))
        return self.sent


class Accounts(Case):
    def names(self):
        return [account["n"] for account in self.message()["p"]]

    def test_those_that_you_use(self):
        self.assertEqual(self.names(), ["Claude", "OpenAI"])
        for only, name in (("claude", "Claude"), ("codex", "OpenAI")):
            self.feeder.accounts = F.Accounts()
            self.used.clear()
            self.used.add(only)
            self.assertEqual(self.names(), [name])

    def test_both_as_long_as_you_use_neither(self):
        self.used.clear()
        self.assertEqual(self.names(), ["Claude", "OpenAI"])

    def test_one_that_you_begin_to_use_joins_in_and_stays(self):
        self.used.remove("codex")
        self.assertEqual(self.names(), ["Claude"])
        self.codex.agents = [agent("a")]  # from wherever it comes
        self.assertEqual(self.names(), ["Claude", "OpenAI"])
        self.codex.agents = []
        self.used.clear()  # such as for a moment during an update
        self.assertEqual(self.names(), ["Claude", "OpenAI"])

    def test_your_choice(self):
        for choice, names in (("claude", ["Claude"]), ("openai", ["OpenAI"]), ("both", ["Claude", "OpenAI"])):
            self.feeder.settings.set(accounts=choice)
            self.assertEqual(self.names(), names)

    def test_one_that_is_not_shown_is_left_alone(self):
        self.feeder.settings.set(accounts="claude")
        self.message()
        self.message()
        self.codex.agents = [agent("a", "ask", why="has a question")]
        before = self.codex.polled
        msg = self.message()
        self.assertEqual((self.codex.polled, self.feeder.codex.maybe_poll.called), (before, False))
        self.assertNotIn("q", msg)

    def test_nobody_is_asked_for_limits_while_nobody_is_there(self):
        for self.feeder.away, asked in ((0, True), (1, True), (2, False)):
            self.feeder.codex.maybe_poll.reset_mock()
            self.feeder.choose_accounts()
            self.assertEqual(self.feeder.codex.maybe_poll.called, asked)

    def test_agents_belong_to_the_account_that_the_meter_knows(self):
        self.feeder.settings.set(accounts="openai")
        self.codex.agents = [agent("a"), agent("b", "ask", why="has a question", since=NOW - 5)]
        msg = self.message()
        self.assertEqual([(a["n"], a["a"]) for a in msg["p"]], [("OpenAI", 1)])
        self.assertEqual(([line["p"] for line in msg["g"]], msg["q"]["p"]), ([0], 0))
        self.feeder.settings.set(accounts="both")
        msg = self.message()
        self.assertEqual(([line["p"] for line in msg["g"]], msg["q"]["p"]), ([1], 1))


class Menu(Case):
    def test_mac_only_updates_without_opening_usb(self):
        msg = self.message()
        with mock.patch.dict(os.environ, PIPNIK_MAC_ONLY="1"), mock.patch.object(F, "Finder") as finder, \
                mock.patch.object(F, "Lender") as lender, mock.patch.object(F, "Feeder") as feeder, \
                mock.patch.object(F, "log"), mock.patch.object(F, "trim_log"), \
                mock.patch.object(F.select, "select", side_effect=StopIteration), \
                mock.patch.object(F, "write_json") as write:
            self.feeder.menu = F.Menu()
            feeder.return_value = self.feeder
            self.change(self.feeder.agents, start=lambda: None)
            self.change(self.feeder, message=lambda now: msg)
            lender.return_value.lent.return_value = False
            lender.return_value.watch.return_value = []
            with self.assertRaises(StopIteration):
                F.run_forever()
            finder.assert_not_called()
            snapshot = write.call_args.args[1]
            self.assertTrue(snapshot["macOnly"])
            self.assertIsNone(snapshot["board"])
            self.assertTrue(snapshot["providers"])


    @unittest.skipUnless(sys.platform == "darwin", "macOS menu app")
    def test_swift_reads_usage_remaining_and_rejects_old_data(self):
        msg = self.message()
        msg["q"] = {"j": "private"}
        msg["p"][0]["w"] = [dict(msg["p"][0]["w"][0], u=97)]
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(F, "STATE_DIR", tmp):
            F.Menu().publish(msg, None, self.feeder.settings.get(), 3, "Terminal")
            check = Path(tmp) / "check"
            subprocess.run(["swiftc", root / "mac/Snapshot.swift", root / "tests/MenuCheck.swift",
                            "-o", check], check=True)
            subprocess.run([check, Path(tmp) / "menu.json", str(NOW)], check=True)

    def test_minimal_snapshot_and_heartbeat(self):
        msg = self.message()
        msg.update(q={"j": "private"}, g=[{"j": "private"}])
        msg["p"][0]["w"] = [dict(msg["p"][0]["w"][0], u=97, extra="private")]
        menu = F.Menu()
        with mock.patch.object(F, "write_json") as write:
            def publish(board=None):
                menu.publish(msg, board, self.feeder.settings.get(), 3, "Terminal")

            publish()
            snapshot = write.call_args.args[1]
            self.assertNotIn("private", json.dumps(snapshot))
            self.assertIsNone(snapshot["board"])
            self.assertTrue(snapshot["waiting"])
            self.assertEqual(snapshot["app"], "Terminal")
            self.assertEqual(snapshot["providers"][0]["windows"][0]["used"], 97)
            self.assertEqual(snapshot["coats"][-1], "mint")
            msg["t"] += 1
            publish()
            write.assert_called_once()
            publish("s3-lcd-320x480")
            self.assertEqual(write.call_count, 2)
            msg["t"] += F.SEND_INTERVAL
            publish("s3-lcd-320x480")
            self.assertEqual(write.call_count, 3)
            with mock.patch.object(F, "log") as log:
                write.side_effect = OSError()
                publish()
                publish()
                log.assert_called_once()
                write.side_effect = None
                publish()
                write.side_effect = OSError()
                publish("s3-lcd-320x480")
                self.assertEqual(log.call_count, 2)


class Messages(Case):
    def test_the_companion_and_the_look(self):
        msg = self.message()
        self.assertEqual((msg["b"]["n"], msg["k"]), ("Pip", 1))
        for change, look in ((dict(look="plain"), 0), (dict(case=True), 2), (dict(look="rocket"), 3)):
            self.feeder.settings.set(**change)
            self.assertEqual(self.message()["k"], look)
        self.feeder.settings.set(companion=False)
        msg = self.message()
        self.assertFalse({"b", "a"} & set(msg))

    def test_sounds_only_when_wanted_and_somebody_may_hear_them(self):
        self.feeder.look_for_user = lambda now: None
        self.message()
        for wanted, away in ((False, 0), (True, 0), (True, 1), (True, 2)):
            self.feeder.settings.set(sounds=wanted)
            self.feeder.away = away
            self.history.total += 1
            self.message()
            self.played.append((wanted, away))
        self.assertEqual(self.played, [(False, 0), "Purr", (True, 0), "Purr", (True, 1), (True, 2)])

    def test_what_deserves_a_sound(self):
        ear = sounds.Ear()
        steps = [((5, "a"), None), ((5, "a"), None), ((5, None), None), ((6, None), "Purr"), ((6, "b"), "Ping"),
                 ((7, "b"), "Purr"), ((8, "c"), "Ping"), ((8, None), None)]
        self.assertEqual([ear.hear(*step) for step, _ in steps], [sound for _, sound in steps])
        for name in (sounds.FINISHED, sounds.WAITING):
            self.assertTrue(os.path.exists("/System/Library/Sounds/%s.aiff" % name))


class SomebodyThere(Case):
    def look(self, at, idle_for):
        self.change(F, idle_seconds=lambda: idle_for)
        self.feeder.look_for_user(NOW + at)
        return self.feeder.away

    def test_welcome_after_a_break(self):
        look, orders = self.look, self.feeder.orders
        self.assertEqual([look(0, 2), look(200, 200), look(210, 1)], [0, 0, 0])  # a short pause
        self.assertEqual(orders, [])
        for at, state in ((300, "run"), (400, "ready"), (500, "run"), (600, "ready")):
            self.history.record([[agent("a", state)]], NOW + at)
        self.assertEqual([look(210 + 1000, 1000), look(210 + 8000, 8000)], [1, 2])
        self.assertEqual(look(9000, 3), 0)
        self.assertEqual(orders, [{"cmd": "greet", "n": 2}])
        look(9010, 0)
        self.assertEqual(look(20000, 20000 - 9010), 2)
        self.assertEqual(look(20010, None), 2)  # not knowing is not the same as being back
        self.assertEqual(len(orders), 1)

    def test_the_new_year_waits_for_somebody_to_see_it(self):
        eve, morning = (time.mktime((2026 + i, 12 - 11 * i, 31 - 30 * i, 9, 0, 0, 0, 0, -1)) for i in (0, 1))
        feeder = self.feeder  # so far, it cannot tell whether anyone is there
        self.assertEqual(feeder.festivities(morning), [])
        feeder.last_used = eve
        self.assertEqual(feeder.festivities(eve), [])
        feeder.away = 2
        self.assertEqual(feeder.festivities(morning), [])
        feeder.away = 0
        self.assertEqual(feeder.festivities(morning), [{"cmd": "party", "v": "Happy 2027!"}])
        self.assertEqual(feeder.festivities(morning + 1), [])


class TheButton(Case):
    def test_it_opens_the_app_of_the_agent_that_is_waiting(self):
        self.claude.agents = [agent("a", "ask", why="has a question")]
        self.assertEqual(self.message()["q"]["o"], "T3 Code")
        self.assertEqual(self.press("noise", '{"ev":"open"', {"dev": "pipnik"}, {"ev": "open"}), [{"cmd": "toast", "v": "opening T3 Code"}])
        self.assertEqual(self.opened, [("a", True), ("a", False)])
        self.claude.agents = []
        self.message()
        self.assertEqual(self.press({"ev": "open"}), [{"cmd": "toast", "v": "can't find its app"}])

    def test_what_the_game_and_the_badges_report(self):
        self.press({"ev": "tower", "n": 21, "row": 6}, {"ev": "badge", "n": 10}, {"ev": "tower"}, {"ev": "badge"})
        self.assertEqual((list(self.history.badges), self.history.unseen), (["tower", "bullseye"], ["bullseye"]))

    def test_the_next_coat(self):
        self.history.award(["first"])
        coats = self.press(*[{"ev": "coat"}] * 4)
        self.assertEqual([line["v"] for line in coats], ["ginger coat", "midnight coat", "cloud coat", "ginger coat"])
        self.assertEqual(self.feeder.settings.get()["coat"], "ginger")
        self.feeder.settings.path = os.path.join(F.SETTINGS, "impossible")
        self.assertEqual(self.press({"ev": "coat"})[-1]["v"], "no other coat")


class TheLog(unittest.TestCase):
    def test_it_starts_over_once_it_has_grown_long(self):
        with tempfile.TemporaryFile() as f, mock.patch.object(F.os, "fstat", side_effect=lambda fd: os.stat(f.fileno())), \
                mock.patch.object(F.os, "ftruncate", side_effect=lambda fd, size: f.truncate(size)), mock.patch.object(F.os, "lseek"):
            f.write(b"x" * F.LOG_LIMIT)
            f.flush()
            F.trim_log()
            self.assertEqual(os.stat(f.fileno()).st_size, F.LOG_LIMIT)
            f.write(b"x")
            f.flush()
            F.trim_log()
            self.assertEqual(os.stat(f.fileno()).st_size, 0)


if __name__ == "__main__":
    unittest.main()
