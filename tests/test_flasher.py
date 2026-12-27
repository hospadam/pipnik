#!/usr/bin/env python3
"""Tests for flasher.py, all of them without a board. Run with: python3 tests/test_flasher.py"""

import contextlib
import io
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "host"))
import flasher as F
from device import Trouble

SAVED_FROM, SAVED_TO = F.SAVED


def image(chip=F.CHIP_ID, saved=0xFF):
    """Something with the shape of the firmware."""
    data = bytearray(b"\x11" * 0x20000)
    data[0] = data[0x10000] = 0xE9
    data[12], data[13] = chip, 0
    data[0x1000C:0x1000E] = data[12:14]
    data[SAVED_FROM:SAVED_TO] = bytes([saved]) * (SAVED_TO - SAVED_FROM)
    return bytes(data)


class Port:
    """A meter that answers."""

    def __init__(self, version=F.VERSION):
        self.info = {"fw": version}
        self.closed = False

    def close(self):
        self.closed = True


class Images(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def file(self, data):
        path = os.path.join(self.tmp, "x.bin")
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_only_firmware_for_this_chip_will_do(self):
        self.assertEqual(F.check(self.file(image())), image())
        for data, says in ((b"", "not a complete image"), (b"\xe9" * 100, "not a complete image"), (b"<html>" * 0x10000, "not a complete image"),
                           (image()[0x10000:], "not a complete image"), (image(chip=9), "another chip")):
            with self.assertRaisesRegex(Trouble, says):
                F.check(self.file(data))

    def test_hosyond_checks_both_headers_and_uses_the_s3_rom(self):
        data = image(chip=9)
        self.assertEqual(F.check(self.file(data), "hosyond"), data)
        for wrong in (image(), data[:0x10000] + image()[0x10000:]):
            with self.assertRaisesRegex(Trouble, "another chip"):
                F.check(self.file(wrong), "hosyond")
        with mock.patch.object(F, "esptool", return_value=["esptool"]), mock.patch.object(
            F.subprocess, "run", return_value=mock.Mock(returncode=0)
        ) as run:
            F.write("/dev/usb", data, True, target="hosyond")
            self.assertEqual(run.call_args[0][0][1:3], ["--chip", "esp32s3"])

    def written(self, data, everything):
        """What ends up where."""
        args = F.pieces(data, self.tmp, everything)
        out = {}
        for at, path in zip(args[::2], args[1::2]):
            with open(path, "rb") as f:
                out[int(at, 16)] = f.read()
        return out

    def test_an_update_leaves_what_the_meter_has_saved_alone(self):
        self.assertEqual(self.written(image(), everything=True), {0: image()})
        got = self.written(image(), everything=False)
        self.assertEqual(got, {0: image()[:SAVED_FROM], SAVED_TO: image()[SAVED_TO:]})

    def test_an_image_with_something_to_put_there_is_written_whole(self):
        self.assertEqual(list(self.written(image(saved=0), everything=False)), [0])

    def test_which_of_two_versions_is_newer(self):
        self.assertGreater(F.numbers("1.10.0"), F.numbers("1.9.3"))
        self.assertEqual(F.numbers("?"), [])


@unittest.skipUnless(os.path.exists(F.BUILT), "no firmware has been built here")
class Built(unittest.TestCase):
    """The firmware that was built last."""

    def test_hosyond_image_preserves_preferences(self):
        path = os.path.join(F.FIRMWARE, ".pio", "build", "s3-lcd-320x480", "firmware.factory.bin")
        if not os.path.exists(path):
            self.skipTest("no S3 build")
        data = F.check(path, "hosyond")
        self.assertEqual(data[3] >> 4, 4)
        self.assertEqual(set(data[SAVED_FROM:SAVED_TO]), {0xFF})
        self.assertEqual(struct.unpack_from("<II", data, 0x8004), (SAVED_FROM, SAVED_TO - SAVED_FROM))

    def test_waveshare_image_fits_4mb_and_preserves_preferences(self):
        data = F.check(F.BUILT)
        self.assertEqual(data[3] >> 4, 2)  # it is for 4 MB of flash, which is what the maker lists
        parts = {}
        for at in range(0x8000, 0x8C00, 32):
            magic, _, _, start, size, name = struct.unpack("<HBBII16s", data[at:at + 28])
            if magic == 0x50AA:
                parts[name.rstrip(b"\0")] = (start, start + size)
        self.assertLessEqual(max(end for _, end in parts.values()), 4 << 20)
        self.assertEqual(parts[b"nvs"], F.SAVED)
        self.assertEqual(set(data[SAVED_FROM:SAVED_TO]), {0xFF})


class Boards(unittest.TestCase):
    def choose(self, boards, model=None, port=None):
        meter = Port() if model is not None else None
        if model:
            meter.info["board"] = model
        with mock.patch.object(F, "find_ports", return_value=boards), mock.patch.object(F, "probe", return_value=meter):
            return F.choose(port)

    def test_which_one_it_is(self):
        a, b = ("/dev/a", "A"), ("/dev/b", "B")
        self.assertEqual(self.choose([a]), F.Board(*a, None))
        self.assertEqual(self.choose([a], "").target, "waveshare")
        self.assertEqual(self.choose([a], "c6-lcd-147").target, "waveshare")
        self.assertEqual(self.choose([a, b], "s3-lcd-320x480", port=b[0]), F.Board(*b, F.VERSION, "hosyond"))
        self.assertEqual(self.choose([], port="/dev/c"), F.Board("/dev/c", "", None))

    def test_when_in_doubt_it_asks(self):
        with self.assertRaisesRegex(Trouble, "no board found"):
            self.choose([])
        with self.assertRaisesRegex(Trouble, "unrecognized"):
            self.choose([("/dev/a", "A")], "unknown")
        with self.assertRaisesRegex(Trouble, "/dev/a, /dev/b"):
            self.choose([("/dev/a", "A"), ("/dev/b", "B")], "s3-lcd-320x480")

    def test_detect_before_version_check_or_write(self):
        board = F.Board("/dev/a", "A", F.VERSION, "hosyond")
        with mock.patch.object(F, "borrow", return_value=None), mock.patch.object(F, "choose", return_value=board), \
                mock.patch.object(F, "write") as write, mock.patch.object(F, "wait_for_meter", return_value=Port()):
            with self.assertRaisesRegex(Trouble, "hosyond, not waveshare"):
                F.flash(None, only_if_older=True, target="waveshare")
            write.assert_not_called()
            with tempfile.NamedTemporaryFile() as f:
                f.write(image(9))
                f.flush()
                F.flash(None, path=f.name)
            write.assert_called_once_with(board.port, image(9), everything=False, target="hosyond")


class Flashing(unittest.TestCase):
    def flash(self, runs, answer=True, **how):
        """Returns (what came of it, what was asked, what was written)."""
        asked, written = [], []

        def sure(question, default=True):
            asked.append(default)
            return answer

        with tempfile.NamedTemporaryFile() as f, contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(F, "borrow", return_value=None), \
                mock.patch.object(F, "choose", return_value=F.Board("/dev/a", "A", runs)), \
                mock.patch.object(F, "wait_for_meter", return_value=Port()), \
                mock.patch.object(F, "write", lambda port, data, everything, target: written.append((port, everything))):
            f.write(image())
            f.flush()
            return F.flash(sure, path=f.name, **how), asked, written

    def test_a_board_with_something_else_on_it_takes_a_clear_yes(self):
        self.assertEqual(self.flash(None), (True, [False], [("/dev/a", True)]))
        self.assertEqual(self.flash(None, answer=False), (False, [False], []))

    def test_a_meter_is_updated_without_a_question(self):
        self.assertEqual(self.flash("0.9.0"), (True, [], [("/dev/a", False)]))
        self.assertEqual(self.flash(F.VERSION), (True, [], [("/dev/a", False)]))

    def test_installing_only_updates_an_older_one(self):
        self.assertEqual(self.flash("0.9.0", only_if_older=True)[2], [("/dev/a", False)])
        for version in (F.VERSION, "99.0.0"):
            self.assertEqual(self.flash(version, only_if_older=True), (True, [], []))


class Esptool(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        path = mock.patch.dict(os.environ, {"PATH": self.tmp})
        path.start()
        self.addCleanup(path.stop)

    def program(self, name, says):
        path = os.path.join(self.tmp, name)
        with open(path, "w") as f:
            f.write("#!/bin/sh\necho '%s'\n" % says)
        os.chmod(path, 0o755)
        return path

    def test_the_one_that_is_there_unless_it_is_too_old(self):
        uvx = ["uvx", "-q", "--from", F.ESPTOOL, "python", "-I", "-m", "esptool"]
        self.program("uvx", "")
        self.assertEqual(F.esptool(), uvx)
        path = self.program("esptool.py", "esptool.py v4.7.0\n4.7.0")
        self.assertEqual(F.esptool(), uvx)
        self.program("esptool.py", "esptool.py v4.8.1\n4.8.1")
        self.assertEqual(F.esptool(), [path])

    def test_it_is_fetched_once(self):
        own, commands = os.path.join(self.tmp, "esptool"), []

        class Done:
            returncode = 0

        def run(command):
            commands.append(command)
            os.makedirs(os.path.join(own, "bin"), exist_ok=True)
            open(os.path.join(own, "bin", "python"), "w").close()
            return Done

        with mock.patch.object(F, "OWN_ESPTOOL", own), mock.patch.object(F.subprocess, "run", run), \
                contextlib.redirect_stdout(io.StringIO()):
            first = F.esptool()
            self.assertEqual(F.esptool(), first)
            self.assertEqual(first, [os.path.join(own, "bin", "python"), "-I", "-m", "esptool"])
            self.assertEqual(len(commands), 2)
            Done.returncode = 1  # nothing is left behind when that fails
            F.shutil.rmtree(own)
            self.assertRaises(Trouble, F.esptool)
            self.assertFalse(os.path.exists(own))


if __name__ == "__main__":
    unittest.main()
