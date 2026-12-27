"""Build the Finder installer on Apple silicon. See mac/README.md."""
import os
from pathlib import Path
import plistlib
import runpy
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "out"
APP = OUT / "stage/Pipnik Setup.app"
RES = APP / "Contents/Resources"
PYTHON = OUT / "python/cpython-3.13-macos-aarch64-none"
IDENTITY = os.environ.get("PIPNIK_SIGN", "-")


def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL)


def sign(path):
    options = ["--options", "runtime", "--timestamp"] if IDENTITY != "-" else []
    run("codesign", "--force", "--sign", IDENTITY, *options, path)


def icon():
    icons = OUT / "Pipnik.iconset"
    icons.mkdir(exist_ok=True)
    original = OUT / "Pipnik.png"
    run("sips", "-s", "format", "png", "-z", "1024", "1024", ROOT / "web/page/icon.svg", "--out", original)
    for size in (16, 32, 128, 256, 512):
        for scale, suffix in ((1, ""), (2, "@2x")):
            pixels = str(size * scale)
            run("sips", "-z", pixels, pixels, original, "--out", icons / f"icon_{size}x{size}{suffix}.png")
    run("iconutil", "-c", "icns", icons, "-o", RES / "Pipnik.icns")


def runtime():
    dest = RES / "runtime"
    (dest / "bin").mkdir(parents=True)
    shutil.copy(PYTHON / "bin/python3.13", dest / "bin/python3")
    lib = Path("lib/python3.13")
    shutil.copytree(PYTHON / lib, dest / lib, ignore=shutil.ignore_patterns(
        "__pycache__", "site-packages", "config-*", "ensurepip", "idlelib", "tkinter", "_tkinter.*", "turtledemo"))
    # uv expands the build machine's absolute prefix in Python's compiler settings.
    for config in (dest / lib).glob("_sysconfigdata*.py"):
        config.write_text(config.read_text().replace(str(PYTHON.resolve()), "/usr/local"))
    for module in dest.rglob("*.so"):
        sign(module)
    sign(dest / "bin/python3")
    run(dest / "bin/python3", "-IB", "-c", "import socket, termios, plistlib, json, ssl")


def menu(info):
    app = RES / "Pipnik.app"
    binary = app / "Contents/MacOS/Pipnik"
    binary.parent.mkdir(parents=True)
    run("swiftc", "-O", "-parse-as-library", "-target", "arm64-apple-macos13.0",
        HERE / "Menu.swift", HERE / "Pip.swift", HERE / "Snapshot.swift", "-o", binary)
    metadata = dict(info, CFBundleIdentifier="local.pipnik.menu", CFBundleName="Pipnik",
                    CFBundleExecutable=binary.name, LSUIElement=True)
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps(metadata))
    resources = app / "Contents/Resources"
    resources.mkdir()
    shutil.copy(RES / "Pipnik.icns", resources)
    sign(app)


def build():
    if not PYTHON.exists():
        run("uv", "python", "install", "3.13.18", "--install-dir", OUT / "python", "--no-bin")
    if APP.parent.exists():
        shutil.rmtree(APP.parent)
    RES.mkdir(parents=True)
    binary = APP / "Contents/MacOS/PipnikSetup"
    binary.parent.mkdir()
    run("swiftc", "-O", "-parse-as-library", "-target", "arm64-apple-macos13.0", HERE / "Setup.swift", HERE / "Pip.swift", "-o", binary)
    version = runpy.run_path(str(ROOT / "host/version.py"))["VERSION"]
    info = dict(CFBundleIdentifier="local.pipnik.setup", CFBundleName="Pipnik Setup",
                CFBundleExecutable=binary.name, CFBundlePackageType="APPL", CFBundleIconFile="Pipnik",
                CFBundleVersion=version, CFBundleShortVersionString=version, LSMinimumSystemVersion="13.0",
                NSPrincipalClass="NSApplication", NSHighResolutionCapable=True)
    (APP / "Contents/Info.plist").write_bytes(plistlib.dumps(info))
    for source in [*ROOT.glob("host/*.py"), HERE / "setup_helper.py", ROOT / "LICENSE"]:
        shutil.copy(source, RES)
    icon()
    menu(info)
    runtime()
    sign(APP)
    run("codesign", "--verify", "--deep", "--strict", APP)
    for path in APP.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            if any(os.fsencode(prefix) in data for prefix in (Path.home(), ROOT)):
                raise ValueError(f"Local build path in {path.relative_to(APP)}")
    image = OUT / "Pipnik Setup.dmg"
    run("hdiutil", "create", "-volname", "Pipnik Setup", "-srcfolder", APP.parent, "-format", "UDZO", "-ov", image)
    if IDENTITY != "-":
        run("codesign", "--sign", IDENTITY, "--timestamp", image)
    print(image)


if __name__ == "__main__":
    build()
