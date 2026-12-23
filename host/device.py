"""The meter at the other end of the USB cable: finding it, talking to it, taking pictures of
its screen, and letting other programs have a turn with it.
"""

import fcntl
import glob
import json
import os
import plistlib
import select
import socket
import struct
import subprocess
import sys
import termios
import time
import zlib

from statusline import STATE_DIR

USB_VID = 0x303A  # Espressif
USB_PID = 0x1001  # built-in USB serial/JTAG unit of the ESP32-C6

KNOWN_DEVICES = os.path.join(STATE_DIR, "devices.json")
LENDING = os.path.join(STATE_DIR, "feeder.sock")

verbose = False


class Trouble(Exception):
    """Something that the user has to know about, in words for them."""


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, file=sys.stderr, flush=True)


def debug(msg):
    if verbose:
        log(msg)


def find_ports():
    """(serial port, USB serial number) of each attached device that could be the meter.

    Every ESP32-C3/C6/S3 board has the same USB id, so this alone does not prove a
    device is a meter; see known_serials().
    """
    if not glob.glob("/dev/cu.usbmodem*"):
        return []  # looking there first saves most of the work while nothing is plugged in
    try:
        raw = subprocess.run(
            ["ioreg", "-a", "-r", "-c", "IOUSBHostDevice", "-l"], capture_output=True, timeout=10
        ).stdout
        tree = plistlib.loads(raw) if raw.strip() else []
    except Exception as exc:
        debug("ioreg failed: %s" % exc)
        return []

    def walk(node):
        if isinstance(node, dict):
            yield node
            for child in node.get("IORegistryEntryChildren") or []:
                yield from walk(child)
        elif isinstance(node, list):
            for child in node:
                yield from walk(child)

    found = []
    for node in walk(tree):
        if node.get("idVendor") == USB_VID and node.get("idProduct") == USB_PID:
            serial = str(node.get("USB Serial Number") or node.get("kUSBSerialNumberString") or "")
            for sub in walk(node):
                path = sub.get("IOCalloutDevice")
                if path and all(path != p for p, _ in found):
                    found.append((path, serial))
    return found


def known_serials():
    """USB serial numbers of boards that have answered as a meter before."""
    try:
        with open(KNOWN_DEVICES) as f:
            return [s for s in json.load(f) if isinstance(s, str)]
    except (OSError, ValueError):
        return []


def remember_serial(serial):
    known = known_serials()
    if not serial or serial in known:
        return
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = KNOWN_DEVICES + ".tmp"
    with open(tmp, "w") as f:
        json.dump(known + [serial], f)
    os.replace(tmp, KNOWN_DEVICES)


class Port:
    def __init__(self, path):
        self.path = path
        self.buf = b""
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self.fd, termios.TIOCEXCL)  # one feeder per device
            attrs = termios.tcgetattr(self.fd)
            attrs[0] = 0  # input: raw
            attrs[1] = 0  # output: raw
            attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL  # no HUPCL: don't drop DTR on close
            attrs[3] = 0  # no echo, no line editing
            attrs[4] = attrs[5] = termios.B115200
            attrs[6][termios.VMIN] = 0
            attrs[6][termios.VTIME] = 0
            termios.tcsetattr(self.fd, termios.TCSANOW, attrs)
        except Exception:
            os.close(self.fd)
            raise

    def close(self):
        try:
            os.close(self.fd)
        except OSError:
            pass

    def send(self, obj):
        data = (json.dumps(obj, separators=(",", ":")) + "\n").encode("ascii", "replace")
        deadline = time.time() + 3
        while data:
            _, writable, _ = select.select([], [self.fd], [], 1)
            if writable:
                data = data[os.write(self.fd, data):]
            elif time.time() > deadline:
                raise OSError("write to device timed out")

    def read_lines(self, timeout):
        """Complete lines that arrive within `timeout` seconds; returns as soon as any do."""
        lines = []
        end = time.time() + timeout
        while True:
            ready, _, _ = select.select([self.fd], [], [], max(0.0, end - time.time()))
            if ready:
                chunk = os.read(self.fd, 65536)
                if not chunk:
                    raise OSError("device disconnected")
                self.buf += chunk
                while b"\n" in self.buf:
                    line, self.buf = self.buf.split(b"\n", 1)
                    lines.append(line.decode("utf-8", "replace").strip())
            if lines or time.time() >= end:
                return lines

    def hello(self, attempts=4):
        """Returns the device's current state, or None if this is not a meter.

        The device handles lines in order and echoes the request's id, so a reply also
        confirms that it has handled everything sent before this call.
        """
        ids = set()
        for _ in range(attempts):
            self.last_id = getattr(self, "last_id", 0) + 1
            ids.add(self.last_id)
            self.send({"cmd": "hello", "id": self.last_id})
            end = time.time() + 1.5
            while time.time() < end:
                for line in self.read_lines(end - time.time()):
                    if not line.startswith("{"):
                        continue
                    try:
                        msg = json.loads(line)
                    except ValueError:
                        continue
                    if msg.get("dev") == "pipnik" and msg.get("id") in ids:
                        return msg
        return None


def probe(path, serial="", quiet=False):
    """Opens `path` and returns a Port if a meter answers there, else None."""
    try:
        port = Port(path)
    except OSError as exc:
        if not quiet:
            log("cannot open %s: %s" % (path, exc))
        return None
    try:
        info = port.hello()
    except OSError as exc:
        debug("%s: %s" % (path, exc))
        info = None
    if not info:
        port.close()
        if not quiet:
            log("%s did not answer as a Pipnik (does it have the firmware on it?)" % path)
        return None
    port.info = info
    remember_serial(serial)
    return port


# Why the board last started, as its system numbers the reasons. Not all of them can happen here.
STARTS = {1: "power on", 3: "software", 4: "crash", 5: "hung", 6: "hung", 7: "hung", 9: "low voltage",
          11: "USB", 14: "power glitch", 15: "crash"}


def started(info):
    """When and why the meter last started, to add to a line in the log."""
    if "up" not in info:
        return ""  # firmware from before it said so
    return ", started %d s ago by %s" % (info["up"], STARTS.get(info.get("reset"), "reason %s" % info.get("reset")))


class Finder:
    """Decides which attached boards the long-running feeder may open.

    Opening a port can reset an ESP32, and other ESP32 projects share the meter's USB id. So the
    feeder only opens boards that have answered as a meter before, which is what `pipnik flash`
    and every other command find out.
    """

    RETRY_MIN = 3  # seconds; doubles after each failed attempt
    RETRY_MAX = 300

    def __init__(self, explicit_port=None):
        self.explicit_port = explicit_port
        self.retry = {}  # port -> (earliest next attempt, current delay)

    def connect(self, quiet=False):
        if self.explicit_port:
            return probe(self.explicit_port, quiet=quiet)
        known, now = known_serials(), time.time()
        attached = [(path, serial) for path, serial in find_ports() if serial in known]
        self.retry = {path: self.retry[path] for path, _ in attached if path in self.retry}
        for path, serial in attached:
            # One that stops answering, because it is being written to or has become something
            # else, is tried less and less often.
            if now < self.retry.get(path, (0, 0))[0]:
                continue
            port = probe(path, serial, quiet=quiet)
            if port:
                self.retry.pop(path, None)
                return port
            delay = min(self.RETRY_MAX, self.retry.get(path, (0, self.RETRY_MIN / 2))[1] * 2)
            self.retry[path] = (now + delay, delay)
        return None


def connect_once(explicit_port=None):
    """For one-off commands: try every candidate board, whether remembered or not."""
    boards = [(explicit_port, "")] if explicit_port else find_ports()
    for path, serial in boards:
        port = probe(path, serial, quiet=True)
        if port:
            return port
    if boards:
        raise Trouble("the board at %s does not answer. If it does not run Pipnik yet: pipnik flash" % boards[0][0])
    raise Trouble("the display is not plugged in, or only with a cable that carries no data")


# ---------------------------------------------------------------------------
# Screenshots
# ---------------------------------------------------------------------------


def write_png(path, width, height, rows, scale=1):
    """rows: one bytes object per image row, with a byte each for red, green, blue and, if any of it
    is to be transparent, alpha."""
    channels = len(rows[0]) // width

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    for row in rows:
        if scale > 1:
            row = b"".join(row[i:i + channels] * scale for i in range(0, len(row), channels))
        for _ in range(scale):
            raw += b"\x00" + row
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width * scale, height * scale, 8, 6 if channels == 4 else 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(raw), 9)))
        f.write(chunk(b"IEND", b""))


class ShotParser:
    """Assembles a screenshot from the firmware's text dump, fed one line at a time.

    The dump is "SHOT <w> <h>", then one line of RGB565 hex per row, then "END".
    """

    def __init__(self):
        self.width = self.height = None
        self.rows = []
        self.done = False

    def feed(self, line):
        if self.width is None:
            if line.startswith("SHOT "):
                _, w, h = line.split()
                self.width, self.height = int(w), int(h)
                if self.width == 0:
                    raise RuntimeError("device has no frame buffer to capture")
            return
        if line == "END":
            if len(self.rows) != self.height:
                raise RuntimeError("screenshot incomplete: %d of %d rows" % (len(self.rows), self.height))
            self.done = True
            return
        if len(line) != self.width * 4:
            raise RuntimeError("bad screenshot row (%d chars)" % len(line))
        row = bytearray()
        for i in range(0, len(line), 4):
            c = int(line[i:i + 4], 16)
            r, g, b = (c >> 11) & 0x1F, (c >> 5) & 0x3F, c & 0x1F
            row += bytes(((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)))
        self.rows.append(bytes(row))

    def save(self, path, scale=1):
        write_png(path, self.width, self.height, self.rows, scale)


def screenshot(port, path, scale, attempts=3):
    """Saves what the meter's panel shows, and returns its width and height."""
    while True:
        attempts -= 1
        try:
            return take_shot(port, path, scale)
        except (RuntimeError, TimeoutError) as exc:
            # The meter does not wait for a Mac that is too busy to listen, so parts get lost.
            if not attempts:
                raise Trouble("the picture does not come through: %s" % exc)
            debug("%s, trying again" % exc)


def take_shot(port, path, scale):
    port.send({"cmd": "shot"})
    shot = ShotParser()
    end = time.time() + 4  # allowed silence, not total time
    while time.time() < end:
        for line in port.read_lines(1.0):
            end = time.time() + 4
            shot.feed(line)
            if shot.done:
                shot.save(path, scale)
                return shot.width, shot.height
    raise TimeoutError("no screenshot from device")


# ---------------------------------------------------------------------------
# Taking turns
# ---------------------------------------------------------------------------


class Lender:
    """Lets one-off commands use the meter without stopping the feeder.

    Only one program at a time can have the USB port. A command that wants it connects to
    this socket. The feeder then lets go of the port, says so, and takes it back once the
    command hangs up, which also happens if it crashes.
    """

    def __init__(self, path=LENDING):
        self.sock = self.borrower = None
        self.told = False
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.exists(path):
                os.unlink(path)  # left behind by the feeder before this one
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.bind(path)
            os.chmod(path, 0o600)
            self.sock.listen(4)
            self.sock.setblocking(False)
        except OSError as exc:
            log("one-off commands will need the feeder stopped: %s" % exc)
            self.sock = None

    def watch(self):
        """What to wait for: someone hanging up or, while it is not lent out, asking."""
        s = self.borrower or self.sock
        return [s] if s else []

    def lent(self):
        """Whether someone has or wants the meter. If so, let go of it and call hand_over."""
        if self.borrower:
            try:
                gone = not self.borrower.recv(64)
            except BlockingIOError:
                gone = False
            except OSError:
                gone = True
            if gone:
                self.borrower.close()
                self.borrower = None
        if not self.borrower and self.sock:
            try:
                self.borrower, _ = self.sock.accept()
                self.borrower.setblocking(False)
                self.told = False
            except OSError:
                pass  # nobody is asking
        return self.borrower is not None

    def hand_over(self):
        if not self.told:
            self.told = True
            try:
                self.borrower.sendall(b"yours\n")
            except OSError:
                pass  # it has given up; the next look will show that


def feeder_running(path=LENDING):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(5)
    try:
        s.connect(path)
        return True
    except OSError:
        return False  # there is nobody behind that socket any more, or no socket
    finally:
        s.close()


def borrow(path=LENDING):
    """Has a running feeder let go of the meter. Returns a connection to keep open for as
    long as the meter is needed, or None if there is no feeder running."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(60)  # someone else may have it just now
    try:
        s.connect(path)
        if s.recv(16):
            return s
    except OSError:
        pass
    s.close()
    return None
