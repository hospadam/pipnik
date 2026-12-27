"""Puts the firmware on the board: the one that was released along with this program, a file, or
one built from source just now.

The writing itself is done by esptool, which comes from the maker of the chip. If it is not on
this Mac, it is fetched into a folder of Pipnik's own.
"""

import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from device import Trouble, borrow, find_ports, probe
from version import REPOSITORY, VERSION

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIRMWARE = os.path.join(ROOT, "firmware")  # only there in a copy of the repository
BUILT = os.path.join(FIRMWARE, ".pio", "build", "c6-lcd-147", "firmware.factory.bin")
OWN_ESPTOOL = os.path.expanduser("~/.local/share/pipnik/esptool")  # a virtual environment
ESPTOOL = "esptool>=4.8,<6"

Profile = collections.namedtuple("Profile", "environment chip chip_id suffix")
TARGETS = {
    "waveshare": Profile("c6-lcd-147", "esp32c6", 13, ""),
    "hosyond": Profile("s3-lcd-320x480", "esp32s3", 9, "-hosyond"),
}
CHIP_ID = TARGETS["waveshare"].chip_id
# What the meter remembers by itself, such as which way up it is, is in this part of its memory
# (see default.csv in the Arduino core). A new version of the firmware leaves it alone.
SAVED = (0x9000, 0xE000)


Board = collections.namedtuple("Board", "port serial version target", defaults=[None])  # None if it does not run Pipnik


# ---------------------------------------------------------------------------
# The firmware
# ---------------------------------------------------------------------------


def check(path, target="waveshare"):
    """Makes sure that a file is firmware for this chip, all of it. Returns its bytes."""
    with open(path, "rb") as f:
        image = f.read()
    if image[:1] != b"\xe9" or image[0x10000:0x10001] != b"\xe9":  # the bootloader and the program
        raise Trouble("%s is not a complete image of the firmware" % os.path.basename(path))
    if any(int.from_bytes(image[offset + 12:offset + 14], "little") != TARGETS[target].chip_id
           for offset in (0, 0x10000)):
        raise Trouble("%s is firmware for another chip" % os.path.basename(path))
    return image


def download(folder, target):
    name = "pipnik-%s%s.bin" % (VERSION, TARGETS[target].suffix)
    path = os.path.join(folder, name)
    url = "%s/releases/download/v%s/%s" % (REPOSITORY, VERSION, name)
    print("Downloading the firmware, version %s" % VERSION)
    done = subprocess.run(["curl", "-fsSL", "--retry", "2", "-o", path, url], stderr=subprocess.PIPE)
    if done.returncode:
        raise Trouble(
            "cannot download %s\n  %s\n  To build the firmware from source instead: pipnik flash --build"
            % (url, done.stderr.decode("utf-8", "replace").strip())
        )
    return path


def platformio():
    names = (os.path.join(ROOT, ".venv", "bin", "pio"), "pio", os.path.expanduser("~/.platformio/penv/bin/pio"))
    for name in names:
        path = shutil.which(name)
        if path:
            return path
    raise Trouble(
        "building the firmware takes PlatformIO, and that takes Python 3.10 or later. To get it,\n"
        "  in the folder of the repository:\n"
        "  python3 -m venv .venv && .venv/bin/pip install platformio"
    )


def build(target="waveshare"):
    if not os.path.isdir(FIRMWARE):
        raise Trouble("the source of the firmware is in the repository; run python3 host/pipnik.py flash --board %s --build there" % target)
    print("Building the firmware (the first time, that takes a few minutes and some gigabytes)")
    if subprocess.run([platformio(), "run", "-e", TARGETS[target].environment, "-s"], cwd=FIRMWARE).returncode:
        raise Trouble("the firmware does not build")
    return os.path.join(FIRMWARE, ".pio", "build", TARGETS[target].environment, "firmware.factory.bin")


# ---------------------------------------------------------------------------
# The board
# ---------------------------------------------------------------------------


def esptool():
    """The command to run esptool with. The -I keeps Python from looking for it in the folder that
    you happen to be in."""
    path = shutil.which("esptool") or shutil.which("esptool.py")
    if path:
        out = subprocess.run([path, "version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout
        number = re.search(rb"(\d+)\.(\d+)\.\d+", out)
        if number and (int(number.group(1)), int(number.group(2))) >= (4, 8):
            return [path]
    if shutil.which("uvx"):
        return ["uvx", "-q", "--from", ESPTOOL, "python", "-I", "-m", "esptool"]
    python = os.path.join(OWN_ESPTOOL, "bin", "python")
    if not os.path.exists(python):
        print("Fetching esptool, which writes to the board (once, 30 MB)")
        for command in (
            [sys.executable, "-I", "-m", "venv", OWN_ESPTOOL],
            [python, "-I", "-m", "pip", "install", "-q", "--disable-pip-version-check", ESPTOOL],
        ):
            if subprocess.run(command).returncode:
                shutil.rmtree(OWN_ESPTOOL, ignore_errors=True)
                raise Trouble("cannot fetch esptool")
    return [python, "-I", "-m", "esptool"]


def pieces(image, folder, everything):
    """Splits the image up into files to write, as [address, path, ...]. Unless it is to be
    `everything`, what the meter has saved is left out."""
    parts = [(0, image)]
    start, end = SAVED
    if not everything and set(image[start:end]) == {0xFF}:
        parts = [(0, image[:start]), (end, image[end:])]
    args = []
    for at, data in parts:
        path = os.path.join(folder, "%x.bin" % at)
        with open(path, "wb") as f:
            f.write(data)
        args += [hex(at), path]
    return args


def write(port, image, everything, target="waveshare"):
    with tempfile.TemporaryDirectory() as folder:
        command = esptool() + ["--chip", TARGETS[target].chip, "--port", port, "--baud", "460800", "write_flash"]
        if subprocess.run(command + pieces(image, folder, everything)).returncode:
            raise Trouble(
                "that did not work. Unplug the board, hold its BOOT button while plugging it in\n"
                "  again, let go of it, and try once more"
            )


def choose(explicit_port=None):
    """The board to write to."""
    boards = find_ports()
    if explicit_port:
        boards = [b for b in boards if b[0] == explicit_port] or [(explicit_port, "")]
    if not boards:
        raise Trouble("no board found. Is it plugged in, with a cable that carries data and not only power?")
    if len(boards) > 1:
        raise Trouble(
            "there is more than one board that could be it: %s\n  Say which one with --port, or unplug the others"
            % ", ".join(path for path, _ in boards)
        )
    path, serial = boards[0]
    port = probe(path, serial, quiet=True)
    if not port:
        return Board(path, serial, None)
    port.close()
    return Board(path, serial, port.info.get("fw") or "?", board_target(port.info))


def board_target(info):
    # The original Waveshare release predates the board field.
    model = info.get("board", "c6-lcd-147")
    for name, profile in TARGETS.items():
        if profile.environment == model:
            return name
    raise Trouble("unrecognized Pipnik board")


def wait_for_meter(serial, seconds=12):
    """The meter, once it has started again after being written to, or None."""
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(1)
        for path, found in find_ports():
            if not serial or found == serial:
                port = probe(path, found, quiet=True)
                if port:
                    return port
    return None


def flash(sure, port=None, path=None, from_source=False, only_if_older=False, target=None):
    """Writes the firmware. `sure` is asked before a board loses what is on it now. Returns
    whether the board runs Pipnik in the end."""
    loan = borrow()  # from the feeder, if it is running
    try:
        board = choose(port)
        if target and board.target and board.target != target:
            raise Trouble("the display at %s is %s, not %s" % (board.port, board.target, target))
        target = board.target or target or "waveshare"
        if only_if_older and board.version and numbers(board.version) >= numbers(VERSION):
            print("  The display runs version %s" % board.version)
            return True
        if not board.version and not sure(
            "Install Pipnik for %s on %s? What is on it now will be gone." % (target, board.port),
            default=False,
        ):
            return False
        with tempfile.TemporaryDirectory() as folder:
            # The first Hosyond build is available from this checkout before its first release.
            local = from_source or (target == "hosyond" and VERSION == "1.0.0")
            image = check(path or (build(target) if local else download(folder, target)), target)
        write(board.port, image, everything=not board.version, target=target)
        meter = wait_for_meter(board.serial)
        if not meter:
            raise Trouble("the firmware is on the board, but it does not answer. Unplug it and plug it in again")
        print("  The display runs version %s" % meter.info.get("fw"))
        meter.close()
        return True
    finally:
        if loan:
            loan.close()


def numbers(version):
    """"1.10.0" -> [1, 10, 0], to tell which of two came first."""
    return [int(n) for n in re.findall(r"\d+", version)]
