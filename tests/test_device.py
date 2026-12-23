"""Tests for sharing the meter between the feeder and one-off commands. Run:
python3 tests/test_device.py"""

import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import device


class Starting(unittest.TestCase):
    def test_what_the_log_says_about_it(self):
        self.assertEqual(device.started({"fw": "0.5.0"}), "")
        self.assertEqual(device.started({"up": 3, "reset": 4}), ", started 3 s ago by crash")
        self.assertEqual(device.started({"up": 3, "reset": 8}), ", started 3 s ago by reason 8")


class WhichBoards(unittest.TestCase):
    """The feeder leaves other people's projects alone."""

    def test_only_those_that_have_been_a_meter(self):
        opened, answers = [], {}

        def probe(path, serial="", quiet=False):
            opened.append(path)
            return answers.get(path)

        boards, finder, clock = [("/dev/a", "A"), ("/dev/b", "B")], device.Finder(), mock.Mock(return_value=1000)
        with mock.patch.multiple(device, find_ports=lambda: boards, known_serials=lambda: known, probe=probe), \
                mock.patch.object(device.time, "time", clock):
            known = []
            self.assertIsNone(finder.connect())
            self.assertEqual(opened, [])
            known = ["B"]
            for clock.return_value in range(1000, 1030, 3):  # it does not answer: ever longer pauses
                self.assertIsNone(finder.connect())
            self.assertEqual(opened, ["/dev/b"] * 4)
            boards.pop()  # unplugged...
            finder.connect()
            boards.append(("/dev/b", "B"))  # ...and plugged in again, which is worth a try at once
            answers["/dev/b"] = "a meter"
            self.assertEqual(finder.connect(), "a meter")


class Screenshots(unittest.TestCase):
    WHOLE = ["SHOT 2 2", "ffff0000", "0000f800", "END"]

    def take(self, *answers):
        """Takes a screenshot from a meter that gives these answers. Returns how many it took."""
        answers, asked = list(answers), []

        class FakePort:
            def send(self, obj):
                asked.append(obj)

            def read_lines(self, timeout):
                return answers.pop(0)

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "shot.png")
            self.assertEqual(device.screenshot(FakePort(), path, 1), (2, 2))
            self.assertTrue(os.path.getsize(path))
        return len(asked)

    def test_one_that_arrives_whole(self):
        self.assertEqual(self.take(["noise", *self.WHOLE]), 1)

    def test_one_with_parts_missing_is_taken_again(self):
        self.assertEqual(self.take(["SHOT 2 2", "ffff00000000f800", "END"], self.WHOLE), 2)
        self.assertEqual(self.take(["SHOT 2 2", "ffff0000", "END"], ["00f800", "END"] + self.WHOLE), 2)

    def test_it_does_not_try_for_ever(self):
        with self.assertRaises(device.Trouble):
            self.take(*[["SHOT 2 2", "f"]] * 3)


class TakingTurns(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")  # the path of a socket cannot be long
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "feeder.sock")

    def feeder(self):
        lender = device.Lender(self.path)
        self.addCleanup(lambda: [s.close() for s in (lender.sock, lender.borrower) if s])
        return lender

    def command(self):
        """Starts a command that wants the meter; what it got ends up in the list."""
        got = []
        thread = threading.Thread(target=lambda: got.append(device.borrow(self.path)))
        thread.start()
        self.addCleanup(lambda: (thread.join(5), [s.close() for s in got if s]))
        return got

    def until(self, check):
        end = time.time() + 5
        while not check():
            self.assertLess(time.time(), end)
            time.sleep(0.005)

    def test_one_at_a_time(self):
        lender = self.feeder()
        self.assertFalse(lender.lent())
        first = self.command()
        self.until(lender.lent)
        self.assertEqual(first, [])  # it waits until the feeder has let go of the port
        lender.hand_over()
        self.until(lambda: first)
        second = self.command()
        time.sleep(0.05)
        self.assertTrue(lender.lent())
        lender.hand_over()
        self.assertEqual(second, [])
        first[0].close()
        self.until(lambda: lender.lent() and (lender.hand_over() or second))
        second[0].close()
        self.until(lambda: not lender.lent())

    def test_a_command_that_gives_up(self):
        lender = self.feeder()
        s = device.socket.socket(device.socket.AF_UNIX, device.socket.SOCK_STREAM)
        s.connect(self.path)
        s.close()
        self.until(lambda: not lender.lent())
        self.assertEqual(lender.watch(), [lender.sock])

    def test_no_feeder_running(self):
        self.assertIsNone(device.borrow(self.path))
        open(self.path, "w").close()  # something left behind
        self.assertIsNone(device.borrow(self.path))
        lender = self.feeder()  # which does not bother the next one
        self.assertIsNotNone(lender.sock)

    def test_whether_a_feeder_is_running(self):
        self.assertFalse(device.feeder_running(self.path))
        lender = self.feeder()
        self.assertTrue(device.feeder_running(self.path))
        self.until(lambda: not lender.lent())  # that was only a question
        lender.sock.close()
        self.assertTrue(os.path.exists(self.path))
        self.assertFalse(device.feeder_running(self.path))

    def test_only_the_user_may_ask(self):
        self.feeder()
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
