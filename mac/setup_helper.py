"""Per-user installation with or without a Pipnik display."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

import device
import flasher
import installer
import programs


def identify():
    loan = device.borrow()
    try:
        ports = device.find_ports()
        if not ports:
            raise device.Trouble("Connect your display with a USB data cable, then try again.")
        if len(ports) > 1:
            raise device.Trouble("Leave just one Pipnik connected during setup.")
        path, serial = ports[0]
        if not serial:
            raise device.Trouble("This USB device has no serial number. Try another port.")
        meter = device.probe(path, serial, quiet=True)
        if not meter:
            raise device.Trouble("The display didn’t answer. Check the cable and make sure it has Pipnik firmware.")
        meter.close()
        return flasher.board_target(meter.info).capitalize()
    finally:
        if loan:
            loan.close()


def copy_runtime():
    replace_folder("runtime", os.path.join(installer.SHARE, "runtime"))


def replace_folder(name, target):
    # The installer may be on a disk image or in a temporary Gatekeeper folder.
    # Test the relocated runtime before replacing an existing installation.
    source = os.path.join(os.path.dirname(__file__), name)
    folder = os.path.dirname(target)
    os.makedirs(folder, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged, old = os.path.join(tmp, "new"), os.path.join(tmp, "old")
        shutil.copytree(source, staged, symlinks=True)
        if name == "runtime":
            subprocess.run([os.path.join(staged, "bin", "python3"), "-IB", "-c",
                            "import json, termios, socket, plistlib"], check=True, timeout=15)
        if os.path.exists(target):
            os.rename(target, old)
        try:
            os.rename(staged, target)
        except OSError:
            if os.path.exists(old):
                os.rename(old, target)
            raise


def available(name):
    path = programs.find(name)
    return bool(path and shutil.which(path))


def inspect_mac():
    """Report availability only. Never open a USB device or check credentials."""
    env = programs.recall()
    mode = None if env is None else env.get("PIPNIK_MAC_ONLY") == "1"
    return dict(macOnly=mode, claude=available("claude"), codex=available("codex"))


def setup(claude, mac_only=False):
    # Finder does not inherit custom CLI or account directories from the shell.
    programs.recall()
    model = None if mac_only else identify()
    if os.path.lexists(installer.MENU) and not installer.our_menu():
        raise device.Trouble("Move the existing Pipnik.app out of your Applications folder first.")
    copy_runtime()
    replace_folder("Pipnik.app", installer.MENU)
    installer.copy_program()
    problem = installer.start(mac_only=mac_only)
    if problem:
        raise device.Trouble("Couldn’t start Pipnik at login. Check Login Items in System Settings and retry.")
    for _ in range(50):
        if installer.running() and device.feeder_running():
            break
        time.sleep(0.2)
    else:
        raise device.Trouble("The helper hasn’t started. Allow Pipnik in System Settings → General → Login Items, then retry.")
    message = "Mac-only mode is on." if mac_only else "Your %s is paired." % model
    if claude and not installer.join_status_line(lambda *_: True):
        message += " Claude’s status line could not be updated. Check Claude Code settings."
    if not any(available(name) for name in ("claude", "codex")):
        message += " Install and sign in to Claude Code or Codex to see usage."
    return message


def main(args):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            if args == ["inspect"]:
                message = json.dumps(inspect_mac())
            elif args == ["remove"]:
                installer.uninstall()
                message = "Pipnik has been removed. Your settings and achievements are saved."
            elif args in (["install"], ["install", "claude"], ["mac"], ["mac", "claude"]):
                message = setup("claude" in args, mac_only=args[0] == "mac")
            else:
                raise device.Trouble("Unknown setup action.")
        print(message)
    except (device.Trouble, OSError, subprocess.SubprocessError) as error:
        print(str(error))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
