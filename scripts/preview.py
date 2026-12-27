#!/usr/bin/env python3
"""Draws every screen of the meter on the Mac, using the firmware's own code.

    scripts/preview.py                  all scenes, as two sheets (portrait and landscape)
    scripts/preview.py --hosyond          the 3.5-inch screen, at native resolution
    scripts/preview.py ask busy         just these
    scripts/preview.py --film today     how a scene moves: one frame every 150 ms
    scripts/preview.py --hats           the companion in each of its hats and coats
    scripts/preview.py --docs           the picture and the film in the README, docs/screens.png and
                                        docs/flight.gif; that takes ffmpeg

Pictures go to firmware/sim/out. It takes PlatformIO, but no board.
"""

import argparse
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "firmware", "sim", "out")
EMULATOR = os.path.join(ROOT, "firmware", ".pio", "build", "emulator", "program")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "host"))

import badges  # noqa: E402
import demo  # noqa: E402
import device  # noqa: E402
import flasher  # noqa: E402

NOW = 1791250800  # always the same evening, 19:40 where demo.py is, so that a picture only changes if something else does
GAP = 6
SHOT = {"cmd": "shot"}
DOCS = ("parked", "climb", "busy", "jump", "ask", "landing", "usage", "today", "badges", "towermid", "oracleknows", "party")


def build(environment="emulator"):
    done = subprocess.run([flasher.platformio(), "run", "-e", environment, "-s"], cwd=flasher.FIRMWARE, stderr=subprocess.PIPE)
    if done.returncode:
        sys.exit(done.stderr.decode("utf-8", "replace"))


def shots(rotation, lines):
    """Feeds lines to a fresh meter and returns its screenshots as (width, height, rows)."""
    text = "".join(json.dumps(line) + "\n" for line in lines)
    out = subprocess.run([EMULATOR, str(rotation)], input=text.encode(), capture_output=True, check=True).stdout
    found, shot = [], None
    for line in out.decode().splitlines():
        if line.startswith("SHOT "):
            shot = device.ShotParser()
        if shot:
            shot.feed(line)
            if shot.done:
                found.append((shot.width, shot.height, shot.rows))
                shot = None
    return found


def sheet(path, pictures, columns):
    """Tiles pictures of one size into a single PNG."""
    width, height, _ = pictures[0]
    grey = b"\x50\x50\x58"
    line = [grey * ((width + GAP) * columns + GAP)] * GAP
    rows = list(line)
    for i in range(0, len(pictures), columns):
        band = pictures[i:i + columns]
        for y in range(height):
            row = b"".join(grey * GAP + p[2][y] for p in band)
            rows.append(row + grey * ((len(line[0]) - len(row)) // 3))
        rows += line
    device.write_png(path, len(rows[0]) // 3, len(rows), rows)
    print(path)


def poster(path, pictures, columns, scale=2, gap=12, radius=14):
    """The same for the README: on nothing at all, and with corners as round as those of the display."""
    width, height, _ = pictures[0]

    def alpha(x, y):
        """How much of this pixel is inside, from 0 to 255."""
        dx, dy = (max(0, radius - 0.5 - min(v, size - 1 - v)) for v, size in ((x, width), (y, height)))
        return round(255 * max(0, min(1, radius + 0.5 - math.hypot(dx, dy))))

    # Row by row, each pixel and each row as often as `scale` says.
    masks = [[bytes([alpha(x, y)]) for x in range(width)] for y in range(height)]
    empty, blank = bytes(4 * gap * scale), bytes(4 * scale * (columns * (width + gap) - gap))
    rows = []
    for i in range(0, len(pictures), columns):
        rows += [blank] * (gap * scale if rows else 0)
        for y in range(height):
            parts = [b"".join((p[2][y][3 * x:3 * x + 3] + masks[y][x]) * scale for x in range(width))
                     for p in pictures[i:i + columns]]
            rows += [empty.join(parts).ljust(len(blank), b"\0")] * scale
    device.write_png(path, len(blank) // 4, len(rows), rows)
    print(path)


def film(path, steps, rate=10, scale=2):
    """Plays `steps`, [(line for the meter, seconds until the next)], and films that as a GIF."""
    lines = []
    for line, seconds in steps:
        lines += [line] + [{"sim": "wait", "ms": 1000 // rate}, SHOT] * int(seconds * rate)
    frames = shots(0, lines)
    width, height, _ = frames[0]
    look = "scale=iw*%d:ih*%d:flags=neighbor,split[a][b];[a]palettegen=stats_mode=diff[p];" % (scale, scale)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (width, height),
         "-r", str(rate), "-i", "-", "-filter_complex", look + "[b][p]paletteuse=dither=none:diff_mode=rectangle", path],
        input=b"".join(b"".join(rows) for _, _, rows in frames), check=True,
    )
    print(path)


def main():
    global EMULATOR, OUT
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("scenes", nargs="*")
    ap.add_argument("--film", metavar="SCENE")
    ap.add_argument("--hats", action="store_true")
    ap.add_argument("--hosyond", action="store_true", help="render the 320x480 touchscreen")
    ap.add_argument("--docs", action="store_true")
    ap.add_argument("--step", type=int, default=150, help="milliseconds between the frames of a film")
    ap.add_argument("--rot", type=int, default=0, help="rotation for a film")
    ap.add_argument("--no-build", action="store_true")
    args = ap.parse_args()
    environment = "emulator-s3" if args.hosyond else "emulator"
    if args.hosyond:
        EMULATOR = os.path.join(ROOT, "firmware", ".pio", "build", environment, "program")
        OUT = os.path.join(OUT, "hosyond")
    if not args.no_build:
        build(environment)
    os.makedirs(OUT, exist_ok=True)
    scenes = demo.scenes(NOW, upright=not args.rot % 2)

    if args.film:
        lines = scenes[args.film] + [SHOT, {"sim": "wait", "ms": args.step}] * 12
        pictures = shots(args.rot, lines)
        sheet(os.path.join(OUT, "film-%s.png" % args.film), pictures, 3 if args.rot % 2 else 6)
        return
    if args.hats:
        today = scenes["today"][0]
        looks = [{"h": hat} for hat in range(8)] + [{"h": 0, "c": coat} for coat in range(len(badges.COATS))]
        jobs = [[dict(today, b=dict(today["b"], **look)), *scenes["today"][1:], SHOT] for look in looks]
        with ThreadPoolExecutor() as pool:
            pictures = [p[0] for p in pool.map(lambda lines: shots(0, lines), jobs)]
        sheet(os.path.join(OUT, "hats.png"), pictures, 7)
        return
    if args.docs:
        with ThreadPoolExecutor() as pool:
            pictures = [p[0] for p in pool.map(lambda n: shots(0, scenes[n] + [SHOT]), DOCS)]
        if args.hosyond:
            poster(os.path.join(ROOT, "docs", "hosyond.png"), pictures, 4, scale=1, radius=0)
            return
        poster(os.path.join(ROOT, "docs", "screens.png"), pictures, 6)
        film(os.path.join(ROOT, "docs", "flight.gif"), demo.flight(NOW))
        return
    names = args.scenes or list(scenes)
    with ThreadPoolExecutor() as pool:
        for name, rotation, columns in (("portrait", 0, 9), ("landscape", 1, 5)):
            scenes = demo.scenes(NOW, upright=not rotation)
            pictures = [p[0] for p in pool.map(lambda n: shots(rotation, scenes[n] + [SHOT]), names)]
            sheet(os.path.join(OUT, name + ".png"), pictures, min(columns, len(pictures)))
    print("in order:", " ".join(names))


if __name__ == "__main__":
    main()
