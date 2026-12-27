#!/usr/bin/env python3
"""Tests how the meter behaves, by running the firmware's own code in the emulator.

Run with: scripts/test.sh, which builds the emulator first.
"""

import copy
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "host"))
import agents
import badges
import companion
import demo
import feeder as F
import pipnik
import version

FIRMWARE = os.path.join(HERE, "..", "firmware")
EMULATOR = os.path.join(FIRMWARE, ".pio", "build", "emulator", "program")
NOW = 1_800_000_000
SCENES = demo.scenes(NOW)
USAGE, BUSY, READY = SCENES["usage"][0], SCENES["busy"][0], SCENES["ready"][0]
ASK = SCENES["ask"][0]
MINUTE = 60_000


def source(name):
    with open(os.path.join(FIRMWARE, "src", name)) as f:
        return f.read()


class Meter:
    """An emulated meter. The clock only moves when told to. All messages ask for the given `look`;
    with None, they are left as they are."""

    def __init__(self, *messages, look=0):
        self.look = look
        self.proc = subprocess.Popen([EMULATOR, "0"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.lines = []
        self.id = 0
        for m in messages:
            self.send(m)

    def close(self):
        self.proc.stdin.close()
        self.proc.stdout.close()
        self.proc.wait()

    def send(self, *lines):
        for line in lines:
            if self.look is not None and isinstance(line, dict) and "t" in line:
                line = dict(line, k=self.look)
            self.proc.stdin.write((line if isinstance(line, str) else json.dumps(line)).encode() + b"\n")

    def wait(self, ms, heartbeat=None):
        """Lets time pass; `heartbeat` is a message to repeat so that the link stays up."""
        while heartbeat and ms > 10_000:
            self.send({"sim": "wait", "ms": 10_000}, heartbeat)
            ms -= 10_000
        self.send({"sim": "wait", "ms": ms})

    def button(self, *holds):
        """Presses the button for each time in turn, 100 ms apart, then waits long enough to
        tell a single press from the first of two."""
        for ms in holds:
            self.send({"sim": "button", "v": True})
            self.wait(ms)
            self.send({"sim": "button", "v": False})
            self.wait(100)
        self.wait(400)

    def state(self):
        self.id += 1
        self.send({"cmd": "hello", "id": self.id})
        self.proc.stdin.flush()
        while True:
            line = json.loads(self.proc.stdout.readline())
            if line.get("id") == self.id:
                return line
            self.lines.append(line)

    screen = property(lambda self: self.state()["screen"])
    light = property(lambda self: self.state()["light"])
    led = property(lambda self: self.state()["led"])


TAP = {"cmd": "press", "v": "tap"}
SHOT = {"cmd": "shot"}


class Case(unittest.TestCase):
    LOOK, HOME, TO_USAGE = 0, "usage", []  # plain screens; the presses it takes from home to the usage page
    LANDING = 0  # how long it takes to get home after the last agent has stopped

    def meter(self, *messages):
        m = Meter(*messages, look=self.LOOK)
        self.addCleanup(m.close)
        return m


class Aboard:
    """To run the tests of a class once more, with the inside of a rocket on the screen."""

    LOOK, HOME, TO_USAGE, LANDING = 1, "parked", [TAP], 3_300


class Screens(Case):
    def test_what_takes_over_from_what(self):
        m = self.meter()
        self.assertEqual(m.screen, "boot")
        for message, screen in ((USAGE, self.HOME), (BUSY, "work"), (ASK, "ask"), (BUSY, "work"), (USAGE, self.HOME)):
            m.send(message)
            m.wait(self.LANDING)
            self.assertEqual(m.screen, screen)

    def test_running_screen_stays_for_as_long_as_anything_runs(self):
        m = self.meter(BUSY)
        m.wait(30 * MINUTE, heartbeat=BUSY)
        self.assertEqual(m.screen, "work")

    def test_needs_input_holds_until_answered(self):
        m = self.meter(ASK)
        m.wait(30 * MINUTE, heartbeat=ASK)
        self.assertEqual(m.screen, "ask")
        for press in ((100,), (100, 100), (900,)):
            m.button(*press)
            self.assertEqual(m.screen, "ask")

    def test_lost_link(self):
        m = self.meter(BUSY)
        m.wait(44_000)
        self.assertEqual(m.screen, "work")
        m.wait(2_000)
        self.assertEqual(m.screen, "boot")  # no stale usage while offline
        m.wait(2 * MINUTE)
        self.assertEqual(m.screen, "asleep")
        m.send(BUSY)
        self.assertEqual(m.screen, "work")

    def test_a_mac_that_never_shows_up(self):
        m = self.meter()
        m.wait(3 * MINUTE)
        self.assertEqual(m.screen, "asleep")
        m.button(100)
        self.assertEqual(m.screen, "boot")
        m.button(100)
        self.assertEqual(m.screen, "tower")
        m.send(BUSY)
        self.assertEqual(m.screen, "work")

    def test_offline_game_before_first_sync(self):
        m = self.meter()
        m.button(100)
        self.assertEqual(m.screen, "tower")
        m.button(100, 100)
        self.assertEqual(m.screen, "tower")
        m.button(900)
        self.assertEqual(m.screen, "boot")
        m.send(USAGE)
        self.assertEqual(m.screen, self.HOME)


class Pressing(Case):
    def test_tap_looks_at_usage_and_then_comes_back(self):
        m = self.meter(BUSY)
        m.button(100)
        self.assertEqual(m.screen, "usage")
        m.wait(11_000)
        self.assertEqual(m.screen, "usage")
        m.wait(1_000)
        self.assertEqual(m.screen, "work")

    def test_tapping_through_the_pages(self):
        m = self.meter(BUSY)
        seen = []
        for _ in range(6):
            m.button(100)
            seen.append(m.screen)
        self.assertEqual(seen, ["usage", "today", "badges", "tower", "oracle", "work"])
        m = self.meter(USAGE)
        seen = []
        for _ in range(5):
            m.button(100)
            seen.append(m.screen)
        self.assertEqual(seen, ["today", "badges", "tower", "oracle", "usage"])
        m = self.meter({k: v for k, v in USAGE.items() if k != "b"})  # no companion, no game
        m.button(100)
        m.button(100)
        self.assertEqual(m.screen, "usage")

    def test_needs_input_interrupts_a_page(self):
        m = self.meter(BUSY)
        m.button(100)
        m.send(ASK)
        self.assertEqual(m.screen, "ask")

    def test_tap_on_needs_input_asks_the_mac_to_open_the_app(self):
        m = self.meter(ASK)
        m.button(100)
        m.state()
        self.assertEqual(m.lines, [{"ev": "open"}])
        m.send(USAGE)
        m.button(100)
        m.state()
        self.assertEqual(len(m.lines), 1)

    def test_double_tap_changes_brightness_only(self):
        m = self.meter(BUSY)
        m.wait(1_000)
        lights = [m.light]
        for _ in range(3):
            m.button(100, 100)
            m.wait(1_000)
            lights.append(m.light)
            self.assertEqual(m.screen, "work")
        self.assertEqual(lights, [255, 110, 30, 0])
        self.assertEqual(m.state()["saved"][1], 3)

    def test_any_tap_brings_back_a_screen_that_is_off(self):
        m = self.meter(BUSY, {"cmd": "bl", "v": 3})
        m.wait(1_000)
        self.assertEqual(m.light, 0)
        m.button(100)
        m.wait(1_000)
        self.assertEqual((m.light, m.screen), (255, "work"))

    def test_hold_rotates_and_is_remembered(self):
        m = self.meter(BUSY)
        m.button(900)
        s = m.state()
        self.assertEqual((s["rot"], s["w"], s["h"], s["screen"], s["saved"][0]), (1, 320, 172, "work", 1))

    def test_hold_acts_while_still_down_and_once(self):
        m = self.meter(BUSY)
        m.send({"sim": "button", "v": True})
        m.wait(800)
        self.assertEqual(m.state()["rot"], 1)
        m.wait(5_000)
        m.send({"sim": "button", "v": False})
        m.wait(1_000)
        self.assertEqual((m.state()["rot"], m.screen), (1, "work"))

    def test_contact_bounce_is_one_press(self):
        m = self.meter(USAGE)
        for ms in (10, 80, 10):  # chatters on the way down and on the way up
            m.send({"sim": "button", "v": True})
            m.wait(ms)
            m.send({"sim": "button", "v": False})
            m.wait(10)
        m.wait(500)
        self.assertEqual(m.screen, "today")


class Game(Case):
    DROP = {"cmd": "press"}
    START = [DROP] * 4 + [{"cmd": "press", "v": "double"}]  # from the running screen

    def build(self, floors, off):
        return {"sim": "build", "n": floors, "off": off}

    def game(self, m):
        return m.state()["tower"]

    def test_starts_with_a_double_tap_that_changes_nothing_else(self):
        m = self.meter(BUSY)
        for _ in range(4):
            m.button(100)
        m.button(80, 80)
        s = m.state()
        self.assertEqual((s["screen"], s["bl"], s["tower"]["phase"]), ("tower", 0, 1))

    def test_what_sticks_out_breaks_off(self):
        m = self.meter(BUSY, *self.START, self.build(1, 10))
        g = self.game(m)
        self.assertEqual(g["floors"], 1)
        self.assertAlmostEqual(g["w"], 86, delta=0.5)
        m.send(self.build(1, 20))
        self.assertAlmostEqual(self.game(m)["w"], 66, delta=1)

    def test_near_enough_is_perfect_and_a_row_of_them_wins_width_back(self):
        m = self.meter(BUSY, *self.START, self.build(1, 30), self.build(2, 2))
        g = self.game(m)
        self.assertAlmostEqual(g["w"], 66, delta=0.5)
        self.assertEqual(g["row"], 2)
        self.assertEqual(m.led, [25, 25, 25])
        m.send(self.build(2, 0))
        self.assertAlmostEqual(self.game(m)["w"], 78, delta=0.5)
        m.send(self.build(9, 0))
        self.assertEqual(self.game(m)["w"], 96)  # but never wider than it began
        m.send(self.build(1, 6))
        self.assertEqual(self.game(m)["row"], 0)

    def miss(self, m):
        """Drops one when it is nowhere near the building."""
        for _ in range(400):
            if self.game(m)["phase"] == 1 and abs(self.game(m)["off"]) > 55:
                break
            m.wait(20)
        m.send(self.DROP)
        m.wait(200)

    def test_missing_ends_it(self):
        m = self.meter(BUSY, *self.START, self.build(5, 9))
        self.miss(m)
        g = self.game(m)
        self.assertEqual((g["phase"], g["floors"]), (4, 5))
        self.assertEqual((m.state()["best"], m.state()["saved"][2]), (5, 5))
        self.assertEqual(m.lines, [{"ev": "tower", "n": 5, "row": 0}])
        m.send(self.DROP)  # still hammering the button
        self.assertEqual(self.game(m)["phase"], 4)
        m.wait(800)
        m.send(self.DROP)
        g = self.game(m)
        self.assertEqual((g["phase"], g["floors"], g["w"]), (1, 0, 96))
        self.miss(m)
        self.assertEqual((m.state()["best"], m.state()["saved"][2]), (5, 5))
        m.send({"cmd": "best", "v": 0})
        self.assertEqual((m.state()["best"], m.state()["saved"][2]), (0, 0))

    def test_it_only_counts_what_lands(self):
        m = self.meter(BUSY, *self.START)
        m.wait(1_000)
        for _ in range(5):  # the button once, and four times while that floor falls
            m.send(self.DROP)
            m.wait(20)
        m.wait(400)
        self.assertEqual(self.game(m)["floors"], 1)

    def test_needs_input_comes_first_and_the_game_waits(self):
        m = self.meter(BUSY, *self.START, self.build(3, 0))
        m.wait(400)
        before = self.game(m)
        m.send(ASK)
        self.assertEqual(m.screen, "ask")
        m.wait(MINUTE, heartbeat=ASK)
        self.assertEqual(m.screen, "ask")
        m.send(BUSY)
        s = m.state()
        self.assertEqual((s["screen"], s["tower"]["paused"]), ("tower", True))
        self.assertAlmostEqual(s["tower"]["off"], before["off"], delta=0.01)
        m.wait(2_000)
        m.send(self.DROP)  # goes on, but does not drop anything
        g = self.game(m)
        self.assertEqual((g["paused"], g["floors"], g["phase"]), (False, 3, 1))
        self.assertEqual(m.lines, [])

    def test_left_alone_it_makes_way(self):
        m = self.meter(BUSY, *self.START, self.build(4, 0))
        m.wait(11_000)
        self.assertEqual(m.screen, "tower")
        m.wait(1_500)
        self.assertEqual((m.screen, m.state()["saved"][2]), ("work", 4))
        self.assertEqual(m.lines, [{"ev": "tower", "n": 4, "row": 4}])

    def test_hold_leaves_without_rotating(self):
        m = self.meter(BUSY, *self.START, self.build(2, 0))
        m.wait(400)
        m.button(900)
        self.assertEqual((m.screen, m.state()["rot"]), ("work", 0))
        for _ in range(4):
            m.button(100)
        m.button(900)  # on the first page it does rotate
        self.assertEqual((m.screen, m.state()["rot"]), ("tower", 1))

    def test_a_new_level_waits_for_the_game_to_end(self):
        before, up = SCENES["levelup"][:2]
        m = self.meter(before, *self.START[1:], self.build(1, 0), up)
        m.wait(5_000)
        self.assertEqual(m.screen, "tower")
        m.button(900)
        self.assertEqual(m.screen, "levelup")

    def test_a_finished_agent_does_not_disturb_the_game(self):
        m = self.meter(BUSY, *self.START, dict(READY, e=BUSY["e"] + 1))
        m.wait(3_000)
        self.assertEqual((m.screen, m.state()["tower"]["paused"]), ("tower", False))


class Badges(Case):
    NEWS = SCENES["newbadge"][0]  # with badge 10 yet to be shown
    SEEN = {"ev": "badge", "n": 10}

    def test_a_new_one_is_shown_once_and_the_mac_is_told(self):
        m = self.meter(self.NEWS)
        m.wait(100)
        self.assertEqual((m.screen, m.lines), ("newbadge", []))
        m.wait(8_000)
        self.assertEqual((m.screen, m.lines), (self.HOME, [self.SEEN]))
        m.send(self.NEWS)  # the Mac did not hear that, so it is told again
        m.wait(1_000)
        self.assertEqual((m.screen, m.lines), (self.HOME, [self.SEEN] * 2))
        m.send(USAGE)
        m.wait(1_000)
        self.assertEqual((m.screen, m.lines), (self.HOME, [self.SEEN] * 2))

    def test_a_press_closes_it(self):
        m = self.meter(self.NEWS)
        m.wait(1_000)
        m.button(100)
        self.assertEqual((m.screen, m.lines), (self.HOME, [self.SEEN]))

    def test_one_after_another(self):
        m = self.meter(self.NEWS)
        m.wait(8_200)
        m.send(dict(self.NEWS, a={"m": 1026, "n": 1}))
        m.wait(100)
        self.assertEqual(m.screen, "newbadge")
        m.wait(8_000)
        self.assertEqual((m.screen, [line["n"] for line in m.lines]), (self.HOME, [10, 1]))

    def test_it_waits_for_someone_to_see_it(self):
        m = self.meter(dict(self.NEWS, w=1))
        m.wait(5_000)
        self.assertEqual((m.screen, m.lines), (self.HOME, []))
        m.send(self.NEWS)
        m.wait(100)
        self.assertEqual(m.screen, "newbadge")

    def test_needs_input_interrupts_it_and_it_starts_over(self):
        m = self.meter(self.NEWS)
        m.wait(5_000)
        ask = dict(self.NEWS, q=ASK["q"])
        m.send(ask)
        self.assertEqual(m.screen, "ask")
        m.wait(MINUTE, heartbeat=ask)
        m.send(self.NEWS)
        m.wait(7_000)
        self.assertEqual((m.screen, m.lines), ("newbadge", []))
        m.wait(1_500)
        self.assertEqual((m.screen, m.lines), (self.HOME, [self.SEEN]))

    def test_it_waits_for_the_game_to_end(self):
        m = self.meter(USAGE, *self.TO_USAGE, *Game.START[1:], {"sim": "build", "n": 2, "off": 0}, self.NEWS)
        m.wait(5_000)
        self.assertEqual(m.screen, "tower")
        m.wait(8_000)
        self.assertEqual(m.screen, "newbadge")

    def test_the_page_stays_open_for_all_of_them(self):
        m = self.meter(USAGE, *self.TO_USAGE)
        m.button(100)
        m.button(100)
        m.wait(29_000, heartbeat=USAGE)
        self.assertEqual(m.screen, "badges")
        m.wait(1_500)
        self.assertEqual(m.screen, self.HOME)

    def test_double_tap_on_the_companions_page_asks_for_another_coat(self):
        m = self.meter(USAGE, *self.TO_USAGE)
        m.button(100)
        m.button(80, 80)
        m.wait(500)
        s = m.state()
        self.assertEqual((s["screen"], s["bl"], m.lines), ("today", 0, [{"ev": "coat"}]))

    def test_nothing_is_news_after_a_change_of_scene(self):
        up = SCENES["levelup"][1]
        m = self.meter(USAGE, {"cmd": "fresh"}, up)
        self.assertEqual((m.screen, m.led), (self.HOME, [0, 0, 0]))
        m = self.meter(USAGE, up)
        self.assertEqual((m.screen, m.led), ("levelup", [0, 45, 0]))

    def test_a_change_of_scene_leaves_an_open_page_alone_unless_told_to(self):
        m = self.meter(USAGE, *self.TO_USAGE)
        m.button(100)
        m.wait(500)
        m.send({"cmd": "fresh"}, USAGE)
        self.assertEqual(m.screen, "today")
        m.send({"cmd": "fresh", "home": True}, USAGE)
        self.assertEqual(m.screen, self.HOME)


class CrystalBall(Case):
    OPEN = [{"cmd": "press", "v": "tap"}] * 4  # from the usage screen
    TWICE = {"cmd": "press", "v": "double"}

    def says(self, m):
        s = m.state()
        self.assertEqual((s["screen"], s["bl"]), ("oracle", 0))
        return s.get("says")

    def test_it_takes_a_moment_to_know(self):
        m = self.meter(USAGE, *self.OPEN)
        self.assertIsNone(self.says(m))
        m.button(80, 80)
        self.assertIsNone(self.says(m))
        m.wait(1_500)
        self.assertTrue(self.says(m))

    def test_never_the_same_answer_twice_in_a_row(self):
        m = self.meter(USAGE, *self.OPEN)
        answers = []
        for i in range(200):
            m.send(self.TWICE)
            m.wait(2_010 + i % 7 * 10)
            m.send(USAGE)
            answers.append(self.says(m))
        self.assertTrue(all(a != b for a, b in zip(answers, answers[1:])))
        self.assertGreater(len(set(answers)), 15)

    def test_the_answer_stays_for_as_long_as_a_page(self):
        m = self.meter(USAGE, *self.OPEN)
        m.wait(11_000)
        m.send(self.TWICE)
        m.wait(11_500)
        self.assertTrue(self.says(m))
        m.wait(1_000)
        self.assertEqual(m.screen, "usage")

    def test_it_forgets_the_question_when_it_is_left(self):
        m = self.meter(USAGE, *self.OPEN, self.TWICE)
        m.wait(3_000)
        m.button(100)
        self.assertEqual(m.screen, "usage")
        m.send(*self.OPEN)
        self.assertIsNone(self.says(m))

    def test_without_the_companion_there_is_none(self):
        m = self.meter({k: v for k, v in USAGE.items() if k != "b"})
        seen = []
        for _ in range(3):
            m.button(100)
            seen.append(m.screen)
        self.assertEqual(seen, ["today", "usage", "today"])

    def test_every_answer_has_room(self):
        answers = re.search(r"ANSWERS\[\] = \{(.*?)\};", source("oracle.cpp"), re.S).group(1)
        answers = re.findall(r'"(.*)"', answers)
        self.assertEqual(len(answers), len(set(answers)))
        for answer in answers:
            self.assertLess(len(answer), 32)
            middle = min((abs(2 * i - len(answer)), i) for i in range(len(answer) + 1) if answer[i:i + 1] in (" ", ""))[1]
            for line in (answer[:middle], answer[middle + 1:]):
                self.assertLessEqual(len(line), 12, answer)


class Party(Case):
    BANG = {"cmd": "party", "v": "Shipped!"}

    def test_fireworks_over_whatever_was_on(self):
        for scene, after in ((BUSY, "work"), (USAGE, self.HOME)):
            m = self.meter(scene, self.BANG)
            m.wait(11_900)
            self.assertEqual(m.screen, "party")
            m.wait(200)
            self.assertEqual(m.screen, after)

    def test_a_press_ends_it(self):
        m = self.meter(BUSY, self.BANG)
        m.button(100)
        self.assertEqual(m.screen, "work")

    def test_the_led_shows_every_colour(self):
        m = self.meter(USAGE, self.BANG)
        seen = []
        for _ in range(12):
            m.wait(100)
            seen.append(m.led)
        self.assertEqual([max(c) for c in zip(*seen)], [40, 40, 40])
        self.assertTrue(all(38 <= sum(c) <= 40 for c in seen), seen)

    def test_needs_input_goes_first_and_the_party_starts_over(self):
        m = self.meter(BUSY, self.BANG)
        m.wait(6_000)
        m.send(ASK)
        self.assertEqual(m.screen, "ask")
        m.wait(MINUTE, heartbeat=ASK)
        m.send(BUSY)
        self.assertEqual(m.screen, "party")
        m.wait(11_000)
        self.assertEqual(m.screen, "party")

    def test_other_news_waits_for_it_to_end(self):
        m = self.meter(USAGE, self.BANG, Badges.NEWS)
        m.wait(5_000)
        self.assertEqual(m.screen, "party")
        m.wait(8_000)
        self.assertEqual(m.screen, "newbadge")

    def test_the_game_waits_too(self):
        m = self.meter(BUSY, *Game.START, self.BANG)
        m.wait(12_200)
        s = m.state()
        self.assertEqual((s["screen"], s["tower"]["paused"]), ("tower", True))


class Celebrating(Case):
    def test_finishing_never_takes_over_from_running_agents(self):
        m = self.meter(BUSY, dict(BUSY, e=BUSY["e"] + 1))
        self.assertEqual(m.screen, "work")
        greens = []
        for _ in range(40):
            greens.append(m.led == [0, 45, 0])
            m.wait(50)
        self.assertEqual(sum(b and not a for a, b in zip([False] + greens, greens)), 3)
        self.assertEqual(m.led[0] > 0, self.LOOK == 1)  # by then, a rocket has its engines on again

    def test_the_last_to_finish_lingers_then_usage(self):
        m = self.meter(BUSY, dict(READY, e=BUSY["e"] + 1))
        self.assertEqual(m.screen, "work")
        m.wait(4_900)
        self.assertEqual(m.screen, "work")
        m.wait(200)
        self.assertEqual(m.screen, self.HOME)

    def test_no_celebration_for_stopping_or_for_a_restart(self):
        m = self.meter(BUSY, dict(USAGE, e=BUSY["e"]))
        m.wait(self.LANDING)
        self.assertEqual((m.screen, m.led), (self.HOME, [0, 0, 0]))
        m = self.meter(dict(USAGE, e=500))  # the first update after switching on
        self.assertEqual(m.led, [0, 0, 0])
        m.send(dict(USAGE, e=3), dict(USAGE, e=3))  # history deleted on the Mac
        self.assertEqual(m.led, [0, 0, 0])

    def test_level_up(self):
        m = self.meter(*SCENES["levelup"][:2])
        self.assertEqual(m.screen, "levelup")
        m.wait(6_100)
        self.assertEqual(m.screen, self.HOME)

    def test_level_up_waits_while_input_is_needed(self):
        up = SCENES["levelup"][1]
        m = self.meter(USAGE, dict(up, q=ASK["q"]))
        self.assertEqual(m.screen, "ask")
        m.wait(8_000)
        m.send(up)
        self.assertEqual(m.screen, "levelup")
        m.button(100)
        self.assertEqual(m.screen, self.HOME)

    def test_level_up_waits_until_someone_is_there(self):
        before, up = SCENES["levelup"][:2]
        m = self.meter(dict(before, w=1), dict(up, w=1))
        m.wait(MINUTE, heartbeat=dict(up, w=1))
        self.assertEqual(m.screen, self.HOME)
        m.send({"cmd": "greet", "n": 1}, up)
        self.assertEqual((m.screen, m.state()["toast"]), (self.HOME, "1 done while away"))
        m.wait(9_000)
        self.assertEqual(m.screen, self.HOME)
        m.wait(1_100)
        self.assertEqual(m.screen, "levelup")
        self.assertNotIn("toast", m.state())
        m.wait(6_100)
        self.assertEqual(m.screen, self.HOME)


class Lights(Case):
    @staticmethod
    def waiting(secs):
        return dict(ASK, q=dict(ASK["q"], s=NOW - secs))

    def test_an_agent_that_waits_for_minutes_is_harder_to_overlook(self):
        m = self.meter(self.waiting(170))
        def changes():
            seen = [(m.wait(50), m.led[2])[1] for _ in range(41)]
            return sum(a != b for a, b in zip(seen, seen[1:]))
        self.assertEqual(changes(), 4)  # in two seconds
        m.wait(9_000)
        self.assertEqual(changes(), 8)

    def test_led_for_needs_input_and_limits(self):
        m = self.meter(self.waiting(60))
        blue = [m.led[2], m.wait(500), m.led[2]]
        self.assertEqual(sorted((blue[0], blue[2])), [0, 60])
        m.send(USAGE)
        m.wait(self.LANDING)
        self.assertEqual(m.led, [0, 0, 0])
        for used, led in ((74, [0, 0, 0]), (75, [14, 7, 0])):
            m.send(dict(USAGE, p=[demo.claude(NOW, demo.week(used, NOW + 9999))]))
            self.assertEqual(m.led, led)
        m.send(dict(USAGE, p=[demo.claude(NOW, demo.week(95, NOW + 9999))]))
        r, g, b = m.led
        self.assertTrue(r >= 6 and g == b == 0)
        m.send(dict(USAGE, p=[demo.claude(NOW, demo.week(95, NOW - 1))]))  # has been reset since
        self.assertEqual(m.led, [0, 0, 0])

    def test_dims_while_you_are_away_unless_something_happens(self):
        away = dict(USAGE, w=1)
        m = self.meter(USAGE)
        m.wait(1_000)
        self.assertEqual(m.light, 255)
        for message, light in ((away, 18), (dict(BUSY, w=1), 255), (away, 18), (dict(ASK, w=1), 255), (away, 18),
                               (dict(away, e=USAGE["e"] + 1), 255), (dict(away, e=USAGE["e"] + 1), 18), (USAGE, 255)):
            m.send(message)
            m.wait(1_000 if light == 255 else 5_000)
            self.assertEqual(m.light, light)

    def test_nobody_there_for_hours_means_no_bright_lights(self):
        m = self.meter(dict(self.waiting(60), w=2))
        m.wait(5_000)
        blue = [m.led[2], m.wait(500), m.led[2]]
        self.assertEqual((m.light, sorted((blue[0], blue[2]))), (18, [0, 7]))
        m.send(ASK)
        m.wait(1_000)
        self.assertEqual(m.light, 255)

    def test_welcome_back(self):
        m = self.meter(BUSY, {"cmd": "greet", "n": 3})
        s = m.state()
        self.assertEqual((s["toast"], s["screen"]), ("3 done while away", "work"))
        m = self.meter(BUSY, {"cmd": "greet", "n": 0})
        self.assertNotIn("toast", m.state())

    def test_announces_the_reset_of_a_limit_that_was_nearly_used_up(self):
        full = dict(USAGE, p=[demo.claude(NOW, demo.five(97, NOW + 5), demo.week(60, NOW + 5))])
        m = self.meter(full)
        m.wait(4_500)
        self.assertNotIn("toast", m.state())
        m.wait(1_000)
        s = m.state()
        self.assertEqual((s["toast"], s["led"][1] > 0), ("CLAUDE 5 HR reset", True))
        m.wait(11_000)
        self.assertNotIn("toast", m.state())
        # The Mac may send the new numbers in the very second it happens.
        m = self.meter(full, dict(USAGE, t=NOW + 5, p=[demo.claude(NOW, demo.five(0, 0))]))
        self.assertEqual(m.state()["toast"], "CLAUDE 5 HR reset")

    def test_resets_nobody_waited_for_are_not_announced(self):
        def quiet(*messages, wait=6_000):
            m = self.meter(*messages)
            m.wait(wait)
            self.assertNotIn("toast", m.state())

        quiet(dict(USAGE, p=[demo.claude(NOW, demo.five(60, NOW + 5))]))  # plenty left
        quiet(dict(USAGE, p=[demo.claude(NOW, demo.five(97, NOW - 5))]))  # long ago, when switched on
        quiet(dict(USAGE, p=[demo.claude(NOW, demo.five(97, NOW + 60))]), wait=61_000)  # the Mac is asleep

    def test_low_brightness_is_never_raised(self):
        m = self.meter(dict(USAGE, w=1), {"cmd": "bl", "v": 3})
        m.wait(5_000)
        self.assertEqual(m.light, 0)

    def test_sleeps_with_the_mac_and_wakes_with_it(self):
        m = self.meter(USAGE)
        m.wait(3 * MINUTE)
        self.assertEqual((m.light, m.led), (18, [0, 0, 0]))
        m.wait(30 * MINUTE)
        self.assertEqual(m.light, 0)
        m.button(100)
        m.wait(1_000)
        self.assertEqual((m.light, m.screen), (255, "boot"))
        m.wait(15_000)
        self.assertEqual((m.light, m.screen), (0, "asleep"))
        m.send(USAGE)
        m.wait(1_000)
        self.assertEqual((m.light, m.screen), (255, self.HOME))


class ScreensAboard(Aboard, Screens):
    pass


class BadgesAboard(Aboard, Badges):
    pass


class PartyAboard(Aboard, Party):
    pass


class CelebratingAboard(Aboard, Celebrating):
    pass


class LightsAboard(Aboard, Lights):
    pass


class Rocket(Aboard, Case):
    def leds(self, m, count=60, every=37):
        seen = []
        for _ in range(count):
            m.wait(every)
            seen.append(m.led)
        return seen

    def test_the_exact_numbers_are_one_tap_away(self):
        m = self.meter(USAGE)
        seen = [m.screen]
        for _ in range(6):
            m.button(100)
            seen.append(m.screen)
        self.assertEqual(seen, ["parked", "usage", "today", "badges", "tower", "oracle", "parked"])

    def test_it_takes_a_companion_and_a_meter_that_stands_upright(self):
        m = self.meter({k: v for k, v in USAGE.items() if k != "b"})
        self.assertEqual(m.screen, "usage")
        m.send(USAGE)
        for rotation, screen in ((1, "usage"), (2, "parked"), (3, "usage"), (0, "parked")):
            m.send({"cmd": "rot", "v": rotation})
            self.assertEqual(m.screen, screen)

    def test_the_look_is_remembered_and_only_written_when_it_changes(self):
        m = self.meter()
        self.assertEqual(m.state()["saved"][3], -1)
        m.look = 0
        m.send(USAGE)
        self.assertEqual((m.screen, m.state()["saved"][3]), ("usage", -1))
        m.look = 3
        m.send(USAGE)
        self.assertEqual((m.screen, m.state()["saved"][3]), ("parked", 3))

    def test_the_led_is_its_exhaust(self):
        m = self.meter(BUSY)
        m.wait(4_000)
        seen = self.leds(m)
        self.assertGreater(len({tuple(c) for c in seen}), 10)  # it flickers...
        for r, g, b in seen:
            self.assertTrue(15 <= r <= 45 and abs(g - r * 0.3) <= 1 and b == 0, (r, g, b))  # ...in orange
        low = dict(BUSY, p=[demo.claude(NOW, demo.week(95, NOW + 9999), a=1)])
        m.send(low)
        self.assertTrue(all(r >= 10 and g == b == 0 for r, g, b in self.leds(m)))  # hardly any fuel left
        m.send(ASK)
        self.assertEqual({tuple(c) for c in self.leds(m)}, {(0, 0, 0), (0, 0, 60)})
        m.send(USAGE)
        m.wait(self.LANDING)
        self.assertEqual(m.led, [0, 0, 0])

    def test_it_burns_brighter_on_the_way_up(self):
        m = self.meter(USAGE, BUSY)
        up = self.leds(m, 40)
        m.wait(3_000)
        self.assertGreater(min(sum(c) for c in up), max(sum(c) for c in self.leds(m, 40)))

    def test_it_lands_even_when_nothing_was_finished(self):
        m = self.meter(BUSY)
        m.wait(4_000)
        m.send(dict(USAGE, e=BUSY["e"]))
        m.wait(3_100)
        self.assertEqual((m.screen, m.led[0] > 0), ("work", True))
        m.wait(200)
        self.assertEqual((m.screen, m.led), ("parked", [0, 0, 0]))

    def test_it_can_turn_round_half_way(self):
        m = self.meter(BUSY)
        m.wait(4_000)
        m.send(USAGE)
        m.wait(1_200)
        m.send(BUSY)
        m.wait(1_000)
        self.assertGreater(sum(m.led), 60)  # on its way up again, but only from there
        m.wait(300)
        self.assertLess(sum(m.led), 60)

    def test_how_far_it_gets(self):
        def flight(secs):
            return dict(BUSY, g=[demo.job(0, "a", since=NOW - 5), demo.job(1, "b", since=NOW - secs), demo.job(0, "c", 1, 1)])

        for minutes, stop in ((0, 0), (9, 0), (10, 1), (29, 1), (30, 2), (74, 2), (75, 3), (129, 3), (130, 4), (9999, 4)):
            self.assertEqual(self.meter(flight(minutes * 60)).state()["stop"], stop)
        m = self.meter(flight(1790))
        m.wait(9_000)
        self.assertEqual(m.state()["stop"], 1)
        m.wait(2_000)
        self.assertEqual(m.state()["stop"], 2)
        m.send(dict(USAGE, e=BUSY["e"]))
        self.assertEqual(m.state()["stop"], 2)  # on the way home, that is where it comes from
        m.wait(self.LANDING)
        self.assertNotIn("stop", m.state())

    def test_no_lift_off_for_what_was_running_already(self):
        m = self.meter(BUSY)
        self.assertLess(m.led[0], 45)
        m = self.meter(USAGE, {"cmd": "fresh"}, BUSY)
        self.assertLess(m.led[0], 45)

    def test_in_its_case_the_light_has_to_get_through_the_plastic(self):
        m = self.meter()
        m.look = 3
        m.send(ASK)
        self.assertEqual({tuple(c) for c in self.leds(m)}, {(0, 0, 0), (0, 0, 240)})
        m.send(BUSY)
        m.wait(4_000)
        self.assertTrue(all(60 <= r <= 180 for r, g, b in self.leds(m)))
        m.send(dict(BUSY, w=2))  # but not all night
        m.wait(100)
        self.assertTrue(all(r <= 23 for r, g, b in self.leds(m)))
        m.send({"cmd": "bl", "v": 3})
        m.wait(100)
        self.assertEqual(m.led, [0, 0, 0])

    def test_in_its_case_holding_the_button_turns_the_picture_all_the_way_round(self):
        m = self.meter()
        m.look = 3
        m.send(USAGE)
        seen = []
        for _ in range(2):
            m.button(900)
            seen.append((m.state()["rot"], m.screen))
        self.assertEqual(seen, [(2, "parked"), (0, "parked")])


class OneAccount(Case):
    """Where two accounts would get a gauge each, for the limit there is least left of, a single
    one gets a gauge for each of its limits."""

    def picture(self, *providers, **more):
        m = self.meter({"cmd": "rot", "v": 0}, dict(USAGE, p=list(providers), **more), SHOT)
        out, _ = m.proc.communicate(timeout=60)
        return out[out.index(b"SHOT "):]

    def pictures(self, *others, **more):
        """What it looks like for some usage of the short limit and the long one."""
        def look(five, week):
            account = demo.claude(NOW, demo.five(five, NOW + 7200), demo.week(week, NOW + 99_999), a=len(more))
            return self.picture(account, *others, **more)

        return look(20, 50), look(30, 50), look(20, 60)

    def test_both_limits_have_a_gauge(self):
        for more in ({}, {"g": [demo.job(0, "pipnik", since=NOW - 60)]}):
            self.assertEqual(len(set(self.pictures(**more))), 3)

    def test_with_two_accounts_the_gauge_is_for_the_fullest_limit(self):
        other = demo.openai(NOW, demo.week(44, NOW + 99_999))
        before, short, long = self.pictures(other, g=[demo.job(0, "pipnik", since=NOW - 60)])
        self.assertEqual(before, short)
        self.assertNotEqual(before, long)

    def test_every_page_is_there(self):
        m = self.meter(SCENES["only"][0])
        seen = [m.screen]
        for _ in range(4 + len(self.TO_USAGE)):
            m.button(100)
            seen.append(m.screen)
        self.assertEqual(seen, [self.HOME] * len(self.TO_USAGE) + ["usage", "today", "badges", "tower", "oracle"])


class OneAccountAboard(Aboard, OneAccount):
    pass


def twisted(value, pick):
    """The same message, but for one value somewhere in it that has no business there."""
    if value and isinstance(value, (dict, list)) and pick.random() < 0.9:
        value = copy.copy(value)
        at = pick.choice(list(value) if isinstance(value, dict) else range(len(value)))
        value[at] = twisted(value[at], pick)
        return value
    return pick.choice((-1, 0, 2, 255, 256, 65_536, -(2**31), 2**32, 2**64, 0.5, -1e30, True, None, "", "x" * 300, [], [9] * 50, {}))


class Messages(Case):
    def test_junk_is_ignored(self):
        m = self.meter(USAGE)
        m.send("", "hello", "{", "[]", "{}", '{"p": 5}', '{"cmd": "dance"}', '{"t": "soon"}')
        self.assertEqual(m.screen, "usage")

    def test_odd_values_do_no_harm(self):
        many = [demo.job(account, "x" * 200, 999, since=NOW + 5000) for account in (9, -1, 255, -(2**31))] * 5
        account = demo.claude(NOW, *[demo.five(-5, 1), demo.week(500, 2**40)] * 3, pl="p" * 99, st="s" * 99, a=999, f=-1)
        m = self.meter(dict(BUSY, p=[account] * 5, g=many, gm=9999, b={"n": "N" * 99, "l": 300, "x": 250, "h": 77, "u": 78},
                            y={"d": [70000] * 9}, z=10**9))
        self.assertEqual(m.screen, "work")
        for _ in range(4):
            m.send(SHOT, {"cmd": "press", "v": "tap"})
        m.send({"cmd": "toast", "v": "t" * 200}, SHOT, dict(BUSY, q={"j": "j" * 99, "y": "y" * 99, "o": "o" * 99, "p": -7}))
        m.send(SHOT)
        out, _ = m.proc.communicate(timeout=20)
        self.assertEqual((m.proc.returncode, out.count(b"END\n")), (0, 6))

    def test_no_value_leads_it_astray(self):
        """The emulator gives up at the first step outside of its memory. The board would go on."""
        messages = [line for lines in SCENES.values() for line in lines if "sim" not in line]
        presses = [{"cmd": "press", "v": v} for v in ("tap", "double", "hold")]
        waits = [{"sim": "wait", "ms": ms} for ms in (50, 1_000, 4_000)]
        for rotation in range(4):
            pick = random.Random(rotation)
            lines = []
            for _ in range(500):
                lines += [twisted(twisted(pick.choice(messages), pick), pick), SHOT, pick.choice(presses), pick.choice(waits)]
            text = "".join(json.dumps(line) + "\n" for line in lines)
            done = subprocess.run([EMULATOR, str(rotation)], input=text.encode(), stdout=subprocess.PIPE, timeout=60)
            self.assertEqual((done.returncode, done.stdout.count(b"END\n")), (0, 500))

    def test_the_largest_update_fits(self):
        room = int(re.search(r"static char buf\[(\d+)\]", source("main.cpp")).group(1))
        account = demo.claude(NOW, demo.five(99.9, NOW, NOW), demo.week(99.9, NOW, NOW), a=99, f=99, pl="x" * 14, st="x" * 40)
        big = {"t": NOW, "z": -43200, "c": 24, "k": 3, "w": 1, "p": [account, account], "gm": 99, "e": 99999,
               "g": [demo.job(1, "x" * 27, 99, 1, NOW)] * 5,
               "q": {"p": 1, "j": "x" * 27, "y": "has a question", "s": NOW, "m": 99, "o": "x" * 15},
               "b": {"n": "x" * 11, "l": 99, "x": 99, "h": 7, "u": 7},
               "y": {"f": 999, "w": 9999, "a": 9999, "m": 9999, "d": [999] * 7}}
        self.assertLess(len(json.dumps(big, separators=(",", ":"))), room * 0.75)

    def test_shared_numbers_agree(self):
        hats = re.search(r"enum class Hat : uint8_t \{(.*?)\}", source("buddy.h")).group(1).split(", ")
        for i, hat in enumerate(h.strip() for h in hats):
            if i:
                self.assertEqual(getattr(companion, hat.upper()), i)
        coats = re.search(r"const Coat COATS\[\] = \{(.*?)\n\};", source("buddy.cpp"), re.S).group(1)
        self.assertEqual(re.findall(r'\{"(\w+)"', coats), [name for name, _ in badges.COATS])
        info = re.search(r"BADGE_INFO\[BADGES\] = \{(.*?)\n\};", source("badges.cpp"), re.S).group(1)
        self.assertEqual(len(re.findall(r"^    \{", info, re.M)), len(badges.BADGES))
        for name, limit in (("tower", badges.TOWER), ("bullseye", badges.BULLSEYE), ("bee", badges.BEE), ("century", badges.CENTURY)):
            self.assertIn('"%d ' % limit, info.splitlines()[1 + badges.BADGES.index(name)])
        self.assertIn("MAX_JOBS = %d;" % agents.MAX_ROWS, source("model.h"))
        self.assertIn('FW_VERSION = "%s"' % version.VERSION, source("app.cpp"))
        with open(os.path.join(HERE, "..", "CHANGELOG.md"), encoding="utf-8") as f:
            self.assertEqual(re.search("^## (.*)$", f.read(), re.M).group(1), version.VERSION)


class Pictures(Case):
    LOOK = None  # each scene has its own
    CLOSE_PAGES = {"sim": "wait", "ms": 31_000}

    def test_every_scene_draws_in_every_rotation(self):
        for rotation in range(4):
            m = self.meter({"cmd": "rot", "v": rotation})
            for lines in SCENES.values():
                m.send(*lines, SHOT, self.CLOSE_PAGES)
            out, _ = m.proc.communicate(timeout=60)
            self.assertEqual((m.proc.returncode, out.count(b"END\n")), (0, len(SCENES)))

    def test_hosyond_scenes_fill_the_rotated_panel(self):
        program = os.path.join(FIRMWARE, ".pio", "build", "emulator-s3", "program")
        for rotation in range(4):
            w, h = (480, 320) if rotation & 1 else (320, 480)
            lines = [line for scene in SCENES.values() for line in (*scene, SHOT, self.CLOSE_PAGES)]
            data = b"".join(json.dumps(line).encode() + b"\n" for line in lines)
            out = subprocess.check_output([program, str(rotation)], input=data, timeout=60)
            shots = out.split(("SHOT %d %d\n" % (w, h)).encode())[1:]
            self.assertEqual(len(shots), len(SCENES))
            for shot in shots:
                rows = shot.split(b"END\n")[0].splitlines()
                self.assertEqual(len(rows), h)
                self.assertTrue(all(len(row) == w * 4 for row in rows))
                self.assertTrue(any(row.strip(b"0") for row in rows))

    def test_the_scene_of_a_page_shows_that_page(self):
        for rotation in (0, 1):  # upright there is a launch pad in front of the first one
            scenes = demo.scenes(NOW, upright=not rotation)
            for page in ("usage", "today", "badges", "tower", "oracle"):
                m = self.meter({"cmd": "rot", "v": rotation}, *scenes[page])
                self.assertEqual(m.screen, page)

    def test_in_its_case_a_demo_lights_up_as_brightly_as_the_real_thing(self):
        for cased, blue in ((False, 60), (True, 240)):
            self.assertEqual(self.meter(*(line for line, _ in pipnik.made_up("ask", True, cased))).led, [0, 0, blue])

    def test_the_tour_shows_everything(self):
        for rotation in (0, 1):
            m = self.meter({"cmd": "rot", "v": rotation})
            brightness, seen = m.state()["bl"], []
            for line, seconds in demo.tour(NOW, upright=not rotation):
                m.send(line)
                m.wait(int(seconds * 1000) - 50)
                seen.append(m.screen)
                m.wait(50)
            home = "usage" if rotation else "parked"
            flight = [home, "work", "work", "ask", "work", "work", "work", home]
            pages = ["usage", "today", "badges", "tower", "oracle", "oracle"][rotation:]
            self.assertEqual(seen, flight + pages + ["party"])
            self.assertEqual(m.state()["bl"], brightness)  # of the presses, none got the wrong page

    def test_a_party_for_something_odd(self):
        texts = ("", " ", "a b", "W" * 80, "Supercalifragilistic expialidocious", " leading", "trailing ")
        for rotation in (0, 1):
            m = self.meter({"cmd": "rot", "v": rotation}, USAGE)
            for text in texts:
                m.send(dict(Party.BANG, v=text), SHOT)
            out, _ = m.proc.communicate(timeout=60)
            self.assertEqual((m.proc.returncode, out.count(b"END\n")), (0, len(texts)))

    def test_the_panel_shows_exactly_what_was_drawn(self):
        # Only changed rows are sent. Setting the rotation sends everything afresh.
        same = {"cmd": "rot", "v": 0}
        m = self.meter({"cmd": "rot", "v": 0})
        for lines in SCENES.values():
            m.send(*lines, SHOT, {"sim": "wait", "ms": 370}, SHOT, same, SHOT,
                   self.CLOSE_PAGES)
        out, _ = m.proc.communicate(timeout=60)
        shots = [shot.split(b"END")[0] for shot in out.split(b"SHOT ")[1:]]
        self.assertEqual(len(shots), 3 * len(SCENES))
        for i, name in enumerate(SCENES):
            before, partly, whole = shots[3 * i:3 * i + 3]
            self.assertEqual(partly, whole, name)
        self.assertNotEqual(before, partly)


class FromTheFeeder(Case):
    def test_a_real_message(self):
        """From this Mac's own data, as far as there is any."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(
                F, **{name: os.path.join(tmp, name) for name in ("HISTORY", "SETTINGS", "PACE")}):
            feeder = F.Feeder()
            feeder.agents.check()
            msg = feeder.message(time.time())
        m = self.meter(msg)
        self.assertIn(m.screen, ("usage", "work", "ask", "newbadge"))  # there is one for two agents at once


if __name__ == "__main__":
    unittest.main()
