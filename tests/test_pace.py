#!/usr/bin/env python3
"""Tests for pace.py. Run with: python3 tests/test_pace.py"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
from pace import Pace, run_out

NOW = 1_800_000_000
HOUR, DAY = 3600, 86400
FIVE, WEEK = 5 * HOUR, 7 * DAY


def account(used, resets, minutes=300, ts=NOW, label="5 HR"):
    return [{"n": "Claude", "ts": ts, "w": [{"l": label, "u": used, "r": resets, "d": minutes}]}]


class RunOut(unittest.TestCase):
    def test_recent_pace_counts_most(self):
        # Idle for hours, then 20% in the last hour: 40% to go takes two more.
        samples = [(NOW - 4 * HOUR, 40), (NOW - HOUR, 40)]
        self.assertAlmostEqual(run_out(samples, 60, NOW + HOUR, FIVE, NOW), NOW + 2 * HOUR, delta=1)

    def test_average_until_there_is_a_history(self):
        # Two days into the week with 50% used: the rest lasts two more days.
        got = run_out([(NOW - 60, 50)], 50, NOW + 5 * DAY, WEEK, NOW)
        self.assertAlmostEqual(got, NOW + 2 * DAY, delta=1)

    def test_nothing_to_say(self):
        early = NOW + WEEK - HOUR  # the window began an hour ago
        self.assertIsNone(run_out([], 3, early, WEEK, NOW))
        self.assertIsNone(run_out([], 0, NOW + HOUR, FIVE, NOW))
        self.assertIsNone(run_out([], 100, NOW + HOUR, FIVE, NOW))
        self.assertIsNone(run_out([], 50, 0, FIVE, NOW))
        self.assertIsNone(run_out([(NOW - HOUR, 50)], 50, NOW + HOUR, FIVE, NOW))  # not in use


class Warnings(unittest.TestCase):
    def warned(self, pace, *args, now=NOW, **kw):
        return "o" in pace.annotate(account(*args, **kw), now)[0]["w"][0]

    def test_warns_only_when_it_runs_out_before_the_reset(self):
        self.assertTrue(self.warned(Pace(), 80, NOW + 2 * HOUR))  # 80% in 3 h: 45 min left
        self.assertFalse(self.warned(Pace(), 40, NOW + 2 * HOUR))

    def test_estimate_holds_still(self):
        got = Pace().annotate(account(80, NOW + 2 * HOUR), NOW)[0]["w"][0]["o"]
        self.assertEqual(got % 600, 0)
        self.assertAlmostEqual(got, NOW + 45 * 60, delta=300)

    def test_a_borderline_warning_does_not_flicker(self):
        pace, resets = Pace(), NOW + 2 * HOUR  # 60% in 3 h is exactly on course
        self.assertFalse(self.warned(pace, 60.2, resets))
        self.assertTrue(self.warned(pace, 63, resets))
        self.assertTrue(self.warned(pace, 63, resets, now=NOW + 500))
        self.assertFalse(self.warned(pace, 63, resets, now=NOW + 2400))

    def test_old_numbers_are_not_used(self):
        self.assertFalse(self.warned(Pace(), 90, NOW + 2 * HOUR, ts=NOW - 3 * HOUR))

    def test_a_new_window_starts_over(self):
        pace = Pace()
        self.warned(pace, 80, NOW + 2 * HOUR)
        later = NOW + 2 * HOUR + 60
        self.assertFalse(self.warned(pace, 1, later + FIVE, now=later, ts=later))
        self.assertEqual(len(pace.windows["Claude/5 HR"]["samples"]), 1)

    def test_wobbling_reset_time_is_the_same_window(self):
        pace = Pace()
        for i in range(5):
            pace.annotate(account(10 + i, NOW + 4 * HOUR + i % 2, ts=NOW + i * 61), NOW + i * 61)
        self.assertEqual(len(pace.windows["Claude/5 HR"]["samples"]), 5)

    def test_history_stays_small_and_survives_a_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "pace.json")
            pace = Pace(path)
            for i in range(0, FIVE, 20):
                pace.annotate(account(i / FIVE * 50, NOW + FIVE, ts=NOW + i), NOW + i)
            samples = pace.windows["Claude/5 HR"]["samples"]
            self.assertLess(len(samples), 70)
            self.assertEqual(Pace(path).windows["Claude/5 HR"]["samples"], samples)
            with open(path, "w") as f:
                f.write("[1, 2")
            self.assertEqual(Pace(path).windows, {})

    def test_a_failed_save_does_no_harm(self):
        with tempfile.NamedTemporaryFile() as f:
            self.assertTrue(self.warned(Pace(f.name + "/pace.json"), 80, NOW + 2 * HOUR))

    def test_accounts_without_numbers(self):
        self.assertEqual(Pace().annotate([{"n": "OpenAI", "ts": 0, "w": []}], NOW)[0]["w"], [])
        self.assertFalse(self.warned(Pace(), 0, 0))
        self.assertFalse(self.warned(Pace(), 50, NOW + HOUR, minutes=0))


if __name__ == "__main__":
    unittest.main()
