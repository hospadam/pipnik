"""Exercise the Finder installer without accessing the user's board or login items."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import unittest
from unittest.mock import patch, Mock

from mac import Mac, HOST

MAC = Path(HOST).parent / "mac"
sys.path[:0] = [str(MAC), HOST]
import setup_helper as setup


class Pairing(unittest.TestCase):
    def test_no_install_without_one_verified_board(self):
        for ports in ([], [("a", "1"), ("b", "2")], [("a", "")], [("a", "1")]):
            with patch.object(setup.device, "borrow") as borrow, \
                    patch.object(setup.device, "find_ports", return_value=ports), \
                    patch.object(setup.device, "probe", return_value=None), \
                    patch.object(setup, "copy_runtime") as copy:
                with self.assertRaises(setup.device.Trouble):
                    setup.setup(False)
                copy.assert_not_called()
                borrow.return_value.close.assert_called_once()

    def test_board_names(self):
        for board, name in [("s3-lcd-320x480", "Hosyond"), ("c6-lcd-147", "Waveshare")]:
            meter = Mock(info={"board": board})
            with patch.object(setup.device, "borrow"), \
                    patch.object(setup.device, "find_ports", return_value=[("a", "1")]), \
                    patch.object(setup.device, "probe", return_value=meter):
                self.assertEqual(setup.identify(), name)
                meter.close.assert_called_once()


RES = MAC / "out/stage/Pipnik Setup.app/Contents/Resources"


@unittest.skipUnless((RES / "runtime/bin/python3").exists(), "build the Mac app first")
class Bundle(Mac):
    def test_install_update_remove(self):
        env = dict(HOME=self.home, PATH=self.path("bin") + ":/usr/bin:/bin:/usr/sbin:/sbin")
        script = """
import setup_helper as s, sys, os, shutil
assert shutil.which("launchctl") == os.environ["HOME"] + "/bin/launchctl"
def identify():
    assert sys.argv[1] == "install", "unexpected USB probe"
    return "Hosyond"
s.identify = identify
s.device.feeder_running = lambda: True
sys.exit(s.main(sys.argv[1:]))
"""
        def run(*args):
            return subprocess.check_output([RES / "runtime/bin/python3", "-EsB", "-c", script, *args],
                                           cwd=RES, env=env, timeout=30, text=True)

        env["CLAUDE_CONFIG_DIR"] = self.path("custom")
        self.settings = self.path("custom/settings.json")
        first = json.loads(run("inspect"))
        self.assertIsNone(first["macOnly"])
        self.assertTrue(first["claude"] and first["codex"])
        env["CLAUDE_BIN"] = self.path("missing")
        self.assertFalse(json.loads(run("inspect"))["claude"])
        del env["CLAUDE_BIN"]
        self.assertIn("Mac-only", run("mac"))
        plist_path = self.path("Library/LaunchAgents/local.pipnik.feeder.plist")
        with open(plist_path, "rb") as plist:
            self.assertEqual(plistlib.load(plist)["EnvironmentVariables"]["PIPNIK_MAC_ONLY"], "1")
        self.assertTrue(json.loads(run("inspect"))["macOnly"])
        self.assertFalse(os.path.exists(self.settings))
        history = self.path(".local/state/pipnik/history.json")
        self.write(history, '{"total": 42}')
        self.assertIn("paired", run("install"))
        self.assertFalse(json.loads(run("inspect"))["macOnly"])
        self.assertEqual(self.read(history), '{"total": 42}')
        with open(plist_path, "rb") as plist:
            self.assertNotIn("PIPNIK_MAC_ONLY", plistlib.load(plist)["EnvironmentVariables"])
        menu = self.path("Applications/Pipnik.app/Contents/MacOS/Pipnik")
        self.assertTrue(os.access(menu, os.X_OK))
        del env["CLAUDE_CONFIG_DIR"]
        self.assertFalse(os.path.exists(self.settings))
        self.assertIn("paired", run("install", "claude"))
        runtime = self.path(".local/share/pipnik/runtime/bin/python3")
        self.assertIn(runtime, self.read(self.settings))
        with open(self.path("Library/LaunchAgents/local.pipnik.feeder.plist"), "rb") as plist:
            self.assertEqual(plistlib.load(plist)["ProgramArguments"][0], runtime)
        result = subprocess.check_output([self.path(".local/bin/pipnik"), "--version"], cwd=self.home, env=env)
        self.assertIn(b"pipnik ", result)
        self.assertIn("removed", run("remove"))
        self.assertFalse(os.path.exists(runtime))
        self.assertFalse(os.path.exists(menu))
        self.assertNotIn("statusline.py", self.read(self.settings))


if __name__ == "__main__":
    unittest.main()
