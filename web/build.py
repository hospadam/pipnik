#!/usr/bin/env python3
"""Builds the web page in which the meter runs in a browser, into web/out.

    web/build.py             builds it
    web/build.py --serve     and shows it at http://localhost:8000

The firmware becomes WebAssembly. That takes PlatformIO, which fetches the libraries that it is made
with, and the C++ compiler of Zig, which is small and also comes with pip.
"""

import functools
import glob
import http.server
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "out")
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(ROOT, "host"))

from device import Trouble  # noqa: E402
from flasher import FIRMWARE, platformio  # noqa: E402

ZIG = "ziglang==0.17.1"
SIM = os.path.join(FIRMWARE, "sim")
LIBRARIES = os.path.join(FIRMWARE, ".pio", "libdeps", "emulator")
GRAPHICS = os.path.join(LIBRARIES, "LovyanGFX", "src")


def compiler():
    for python in (os.path.join(ROOT, ".venv", "bin", "python"), sys.executable):
        if os.path.exists(python) and not subprocess.run([python, "-c", "import ziglang"], stderr=subprocess.DEVNULL).returncode:
            return [python, "-m", "ziglang", "c++"]
    raise Trouble("this takes the compiler of Zig. To get it: .venv/bin/pip install %s" % ZIG)


def build():
    zig = compiler()
    if subprocess.run([platformio(), "pkg", "install", "-e", "emulator", "-s"], cwd=FIRMWARE).returncode:
        raise Trouble("cannot fetch the libraries")
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(os.path.join(HERE, "page"), OUT)
    shutil.copy(os.path.join(ROOT, "docs", "licences.txt"), OUT)
    sources = [os.path.join(HERE, "pipnik.cpp"), os.path.join(SIM, "no_sdl.cpp")]
    sources += sorted(f for f in glob.glob(os.path.join(FIRMWARE, "src", "*.cpp")) if not f.endswith("main.cpp"))
    sources += [os.path.join(GRAPHICS, "lgfx", "v1", name) for name in ("lgfx_v1.cpp", "LGFXBase.cpp", "lgfx_fonts.cpp")]
    done = subprocess.run(
        [*zig, "-target", "wasm32-wasi", "-mexec-model=reactor", "-std=c++17", "-O2", "-fno-exceptions", "-fno-rtti", "-w",
         "-DPIPNIK_SIM", "-include", os.path.join(SIM, "no_sdl.h"), "-I", SIM, "-I", GRAPHICS,
         "-I", os.path.join(LIBRARIES, "ArduinoJson", "src"), *sources, "-Wl,--gc-sections", "-s",
         "-o", os.path.join(OUT, "pipnik.wasm")])
    if done.returncode:
        raise Trouble("the firmware does not build for the web")
    print("The page is in %s" % OUT)


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=OUT)
    print("http://localhost:8000 (stop with Ctrl-C)")
    http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler).serve_forever()


if __name__ == "__main__":
    try:
        build()
        if "--serve" in sys.argv:
            serve()
    except Trouble as exc:
        sys.exit("build.py: %s" % exc)
    except KeyboardInterrupt:
        pass
