#!/usr/bin/env python3
"""Tests for companion.py. Run with: python3 tests/test_companion.py"""

import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import badges as B
import companion as C

NOON = datetime.datetime(2026, 6, 10, 12, 0).timestamp()


def agent(name, state="run", **more):
    return dict({"id": name, "state": state, "project": name}, **more)


class Levels(unittest.TestCase):
    def test_levels(self):
        self.assertEqual([C.level_for(n)[0] for n in (0, 4, 5, 14, 15, 30, 225)], [1, 1, 2, 2, 3, 4, 10])
        self.assertEqual(C.level_for(10), (2, 50))
        level, progress = C.level_for(10**6)
        self.assertEqual(level, 99)
        self.assertLess(progress, 100)

    def test_hats(self):
        june = datetime.date(2026, 6, 10)
        self.assertEqual([C.hat_for(n, june) for n in (1, 3, 6, 10, 15, 20, 50)],
                         [0, C.BOW, C.HEADPHONES, C.BEANIE, C.WIZARD, C.CROWN, C.CROWN])
        self.assertEqual(C.hat_for(20, datetime.date(2026, 12, 22)), C.SANTA)
        self.assertEqual(C.hat_for(1, datetime.date(2027, 1, 1)), C.PARTY)
        self.assertEqual(C.hat_for(20, datetime.date(2026, 12, 27)), C.CROWN)


class Runs(unittest.TestCase):
    def setUp(self):
        self.h = C.History()

    def play(self, *steps):
        """steps: (seconds after noon, agents...)"""
        for at, *agents in steps:
            self.h.record([agents, []], NOON + at)
        return self.h.days[C.History.day_key(NOON)]

    def test_a_run_counts_once_when_it_is_ready(self):
        day = self.play((0, agent("a")), (10, agent("a")), (20, agent("a", "ready")), (30, agent("a", "ready")))
        self.assertEqual((day["finished"], day["worked"], day["longest"], self.h.total), (1, 10, 20, 1))
        day = self.play((40, agent("a")), (50, agent("a", "ready")))
        self.assertEqual((day["finished"], self.h.total), (2, 2))

    def test_closing_or_interrupting_is_not_finishing(self):
        day = self.play((0, agent("a")), (10,), (20, agent("a", "ready")))
        self.assertEqual((day["finished"], self.h.runs), (0, {}))

    def test_waiting_for_the_user_is_not_work(self):
        day = self.play((0, agent("a")), (10, agent("a", "ask")), (20, agent("a", "ask")), (30, agent("a")),
                        (40, agent("a", "ready")))
        self.assertEqual((day["finished"], day["worked"], day["waited"], day["longest"]), (1, 10, 20, 20))

    def test_several_at_once(self):
        day = self.play((0, agent("a"), agent("b"), agent("c", "ask"), agent("d", "ask")),
                        (10, agent("a"), agent("b"), agent("c", "ask"), agent("d", "ask")))
        self.assertEqual((day["worked"], day["waited"]), (20, 10))  # two at work; you kept waiting once

    def test_sleep_does_not_count(self):
        day = self.play((0, agent("a")), (10, agent("a")), (3610, agent("a")), (3620, agent("a", "ready")))
        self.assertEqual((day["worked"], day["longest"]), (10, 20))

    def test_start_can_be_known_from_elsewhere(self):
        self.play((0, agent("a", began=NOON - 300)))
        self.assertEqual(self.h.working_since(), {"a": NOON - 300})
        self.play((10, agent("a", "ask", began=NOON - 1)), (15, agent("a", "ask")))
        self.assertEqual(self.h.working_since(), {"a": NOON - 300 + 15})
        self.assertEqual(C.History().record([[agent("z", began=NOON + 99)]], NOON), None)  # from the future

    def test_a_new_day_starts_at_zero(self):
        self.play((0, agent("a")), (10, agent("a", "ready")))
        later = NOON + 86400
        self.h.record([[agent("b")]], later)
        self.h.record([[agent("b", "ready")]], later + 5)
        got = self.h.snapshot(later + 5)
        self.assertEqual((got["y"]["f"], got["y"]["d"], got["e"]), (1, [0, 0, 0, 0, 0, 1, 1], 2))

    def test_snapshot_announces_a_hat_only_at_its_level(self):
        for total, unlocked in ((14, 0), (15, C.BOW), (30, 0), (75, C.HEADPHONES)):
            self.h.total = total
            self.assertEqual(self.h.snapshot(NOON)["b"]["u"], unlocked, total)


class Badges(unittest.TestCase):
    def setUp(self):
        self.h = C.History()

    def play(self, *steps, start=NOON):
        """steps: (seconds after the start, Claude's agents, and others that Codex runs)"""
        for at, claude, *codex in steps:
            self.h.record([claude, codex[0] if codex else []], start + at)
        return set(self.h.badges)

    def run_once(self, start, length=10):
        # Checked every 10 s, as a longer pause would count as sleep.
        ids = [agent("a")]
        self.play(*[(t, ids) for t in range(0, length, 10)], (length, [agent("a", "ready")]), start=start)
        return set(self.h.badges)

    def test_the_first_run(self):
        self.assertEqual(self.play((0, [agent("a")])), set())
        self.assertEqual(self.play((10, [agent("a", "ready")])), {"first"})

    def test_many_at_once(self):
        four = [agent(c) for c in "abcd"]
        self.assertEqual(self.play((0, [agent("a")], [agent("b", "ready")])), set())
        self.assertEqual(self.play((5, [agent("a")], [agent("b")])), {"duet"})  # of one account or of both
        self.assertEqual(self.play((10, four + [agent("e", "ready")])), {"duet"})
        self.assertEqual(self.play((15, four + [agent("e", "ask")])), {"duet", "house"})

    def test_a_long_run(self):
        self.assertNotIn("marathon", self.run_once(NOON, 3590))
        self.assertIn("marathon", self.run_once(NOON + 4000, 3600))

    def test_time_of_day(self):
        for hour, badge in ((0, "owl"), (4, "owl"), (5, "bird"), (7, "bird"), (8, None), (23, None)):
            self.h = C.History()
            got = self.run_once(datetime.datetime(2026, 6, 10, hour, 30).timestamp())
            self.assertEqual(got, {"first", badge} - {None}, hour)

    def test_a_quick_answer(self):
        for wait, quick in ((1, False), (2, True), (10, True), (11, False)):
            self.h = C.History()
            asks = [(1 + t, [agent("a", "ask")]) for t in range(wait)]
            got = self.play((0, [agent("a")]), *asks, (1 + wait, [agent("a")]))
            self.assertEqual("quick" in got, quick, wait)

    def test_a_quick_answer_is_not_one_from_before_a_restart_or_to_another_agent(self):
        got = self.play((0, [agent("a", "ask")]), (5, [agent("b")]), (6, [agent("a")]))
        self.assertNotIn("quick", got)  # "a" was closed and is back

    def test_many_runs(self):
        for n in range(1, 101):
            got = self.run_once(NOON + 86400 * (n // 30) + n * 20)
            self.assertEqual(("bee" in got, "century" in got), (n >= 25, n >= 100), n)

    def test_days_in_a_row(self):
        for day in (0, 1, 2, 3, 5, 6, 7, 8):  # one short, and a day off
            self.assertNotIn("roll", self.run_once(NOON + day * 86400))
        self.assertIn("roll", self.run_once(NOON + 9 * 86400))
        day = lambda n: datetime.date.fromtimestamp(NOON) + datetime.timedelta(days=n)
        self.assertEqual([B.streak(self.h.days, day(n)) for n in (3, 4, 5, 9, 10, 11)], [4, 4, 1, 5, 5, 0])

    def test_the_game(self):
        self.h.played(19, 4)
        self.assertEqual(self.h.badges, {})
        self.h.played(20, 5)
        self.assertEqual(set(self.h.badges), {"tower", "bullseye"})

    def test_each_is_news_until_the_meter_has_shown_it(self):
        self.play((0, [agent("a")], [agent("b")]), (5, [agent("a", "ready")], [agent("b")]))
        duet, first = 1 << B.BADGES.index("duet"), 1 << B.BADGES.index("first")
        self.assertEqual(self.h.snapshot(NOON)["a"], {"m": duet, "n": B.BADGES.index("duet")})
        self.h.badge_shown(B.BADGES.index("first"))  # not what was on
        self.h.badge_shown(99)
        self.h.badge_shown(B.BADGES.index("duet"))
        self.h.played(20, 0)
        self.assertEqual(self.h.snapshot(NOON)["a"], {"m": duet | first, "n": B.BADGES.index("first")})
        self.h.badge_shown(B.BADGES.index("first"))
        self.assertEqual(self.h.snapshot(NOON)["a"]["k"], 3)  # the third comes with a coat
        self.h.badge_shown(B.BADGES.index("tower"))
        self.assertEqual(set(self.h.snapshot(NOON)["a"]), {"m"})

    def test_coats(self):
        self.assertEqual(B.coats(0), ["cloud", "ginger", "midnight"])
        self.assertEqual(B.coats(12)[-1], "gold")
        self.assertEqual([B.coat_number(c, 3) for c in ("cloud", "mint", "rose", "nonsense")], [0, 3, 0, 0])
        self.assertEqual([B.next_coat(c, 0) for c in ("cloud", "midnight", "gold", None)],
                         ["ginger", "cloud", "cloud", "cloud"])
        self.assertLessEqual(max(takes for _, takes in B.COATS), len(B.BADGES))


class Saving(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "state", "history.json")

    def test_a_restart_changes_nothing(self):
        h = C.History(self.path)
        h.record([[agent("a", began=NOON - 60), agent("b")]], NOON, {"a", "b"})
        h.record([[agent("a"), agent("b", "ready")]], NOON + 5, {"a", "b"})
        again = C.History(self.path)
        self.assertEqual((again.total, again.seen, again.working_since()), (1, ["a", "b"], {"a": NOON - 60}))
        again.record([[agent("a", "ready"), agent("b", "ready")]], NOON + 10, {"a", "b"})
        self.assertEqual((again.total, again.days[C.History.day_key(NOON)]["longest"]), (2, 70))

    def test_badges_are_kept(self):
        h = C.History(self.path)
        h.record([[agent("a")], [agent("b")]], NOON)
        h.record([[agent("a", "ready")], [agent("b")]], NOON + 5)
        h.badge_shown(B.BADGES.index("duet"))
        again = C.History(self.path)
        self.assertEqual((again.badges, again.unseen), (h.badges, ["first"]))
        self.assertEqual(again.badges["duet"], C.History.day_key(NOON))

    def test_old_days_are_forgotten_but_never_a_streak(self):
        day = lambda ago: C.History.day_key(NOON, ago)
        busy, idle = dict(C.History.new_day(), finished=1), C.History.new_day()
        for length, kept in ((200, 201), (9, C.KEEP_DAYS)):
            h = C.History(self.path)
            h.days = {day(ago): dict(busy if ago < length else idle) for ago in range(300)}
            h.save(NOON)
            again = C.History(self.path)
            self.assertEqual((len(again.days), again.snapshot(NOON)["y"]["s"]), (kept, length))

    def test_the_new_year_is_welcomed_once(self):
        at = lambda *when: datetime.datetime(*when).timestamp()
        h = C.History(self.path)
        self.assertIsNone(h.new_year(at(2026, 12, 31, 23, 59)))  # not known what came before
        h = C.History(self.path)
        self.assertIsNone(h.new_year(at(2026, 12, 31, 23, 59, 59)))
        self.assertEqual(h.new_year(at(2027, 1, 1)), 2027)
        self.assertIsNone(h.new_year(at(2027, 1, 1, 0, 0, 1)))
        self.assertIsNone(C.History(self.path).new_year(at(2027, 1, 1, 9)))
        self.assertEqual(C.History(self.path).new_year(at(2028, 1, 3, 9)), 2028)
        self.assertIsNone(C.History(self.path).new_year(at(2027, 1, 1)))  # the clock was wrong

    def test_the_new_year_after_a_history_that_does_not_mention_any(self):
        at = datetime.datetime(2026, 12, 30, 18).timestamp()
        C.write_json(self.path, {"total": 0, "days": {}, "runs": {}, "at": at})
        self.assertEqual(C.History(self.path).new_year(at + 3 * 86400), 2027)

    def test_a_history_from_before_there_were_badges(self):
        day = dict(C.History.new_day(), finished=30, longest=4000)
        C.write_json(self.path, {"total": 30, "days": {C.History.day_key(NOON): day}, "runs": {}, "at": NOON})
        h = C.History(self.path)
        self.assertEqual(sorted(h.badges), ["bee", "first", "marathon"])
        self.assertEqual(sorted(h.unseen), ["bee", "first", "marathon"])

    def test_durations_are_saved_every_minute_not_every_second(self):
        h = C.History(self.path)
        h.record([[agent("a")]], NOON)
        first = os.stat(self.path).st_mtime_ns
        h.record([[agent("a")]], NOON + 1)
        self.assertEqual(os.stat(self.path).st_mtime_ns, first)
        for t in range(2, 70):
            h.record([[agent("a")]], NOON + t)
        self.assertGreater(C.History(self.path).days[C.History.day_key(NOON)]["worked"], 50)

    def test_a_failed_save_is_retried_and_loses_nothing(self):
        with open(os.path.dirname(self.path), "w"):  # a file where the folder should be
            h = C.History(self.path)
            h.record([[agent("a")]], NOON)
            h.record([[agent("a", "ready")]], NOON + 5)
        self.assertEqual(h.total, 1)
        os.remove(os.path.dirname(self.path))
        h.record([[agent("a", "ready")]], NOON + 6)
        self.assertFalse(os.path.exists(self.path))
        h.record([[agent("a", "ready")]], NOON + 5 + C.SAVE_EVERY)
        self.assertEqual(C.History(self.path).total, 1)

    def test_an_unreadable_file_is_kept_aside(self):
        os.makedirs(os.path.dirname(self.path))
        for junk in ("{oops", "[]", '{"total": 3}', '{"total": 1, "days": 5, "runs": {}}'):
            with open(self.path, "w") as f:
                f.write(junk)
            self.assertEqual(C.History(self.path).total, 0)
            with open(self.path + ".unreadable") as f:
                self.assertEqual(f.read(), junk)

    def test_settings_follow_the_file(self):
        s = C.Settings(self.path)
        fresh = {"name": "Pip", "companion": True, "coat": "cloud", "look": "rocket", "case": False, "sounds": False,
                 "accounts": "auto"}
        self.assertEqual(s.get(), fresh)
        C.Settings(self.path).set(name="Mochi")
        self.assertEqual(s.get()["name"], "Mochi")
        with open(self.path, "w") as f:  # saved by an earlier version
            f.write('{"name": "Mochi", "sounds": true}')
        self.assertEqual(s.get(), dict(fresh, name="Mochi", sounds=True))
        with open(self.path, "w") as f:
            f.write("nonsense")
        self.assertEqual(s.get()["name"], "Pip")

    def test_names(self):
        self.assertEqual(C.printable("  Mochi  ", 11), "Mochi")
        self.assertEqual(C.printable("Zoë the Great Cat", 11), "Zo the Grea")
        self.assertEqual(C.printable("Pip and Mochi", 4), "Pip")
        self.assertEqual(C.printable("🐱", 11), "")


if __name__ == "__main__":
    unittest.main()
