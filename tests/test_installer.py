#!/usr/bin/env python3
"""Tests for installer.py. Run with: python3 tests/test_installer.py"""

import json
import os
import plistlib
import shlex
import subprocess
import sys
import unittest
from unittest import mock

from mac import HOST, Mac

sys.path.insert(0, HOST)
import installer as I
from version import VERSION

OURS = "~/.local/share/pipnik/statusline.py"


def settings(command, **more):
    return {"model": "opus", "statusLine": dict({"type": "command", "command": command}, **more)}


class StatusLine(unittest.TestCase):
    """What becomes of Claude Code's settings."""

    def setUp(self):
        python = mock.patch.object(I, "python", return_value="/usr/bin/python3")
        python.start()
        self.addCleanup(python.stop)

    def test_where_there_was_none(self):
        self.assertEqual(I.with_ours({"model": "opus"}), settings("/usr/bin/python3 " + OURS))
        self.assertEqual(I.without_ours(I.with_ours({"model": "opus"})), {"model": "opus"})

    def test_one_that_was_there_stays_and_comes_back(self):
        for command in ("~/bin/line.sh", "npx -y ccusage statusline", "jq -r '.model.display_name' | tr -d \"x\"", "echo \"it's $((1 + 1))\""):
            before = settings(command, padding=2)
            during = I.with_ours(before)
            self.assertEqual(during["statusLine"]["padding"], 2)
            self.assertEqual(I.inside(I.status_line(during)), command)
            self.assertEqual(I.without_ours(during), before)
            # What a shell makes of it.
            words = shlex.split(I.status_line(during))
            self.assertEqual(words, ["/usr/bin/python3", OURS, command])

    def test_installing_again_does_not_wrap_it_twice(self):
        for before in ({}, settings("~/bin/line.sh")):
            once = I.with_ours(before)
            self.assertEqual(I.with_ours(once), once)
            with mock.patch.object(I, "python", return_value="/opt/homebrew/bin/python3"):
                self.assertEqual(I.without_ours(I.with_ours(once)), before)

    def test_taking_it_out_leaves_anything_else_alone(self):
        for other in ({}, settings("~/bin/line.sh"), settings("echo 'unbalanced"), {"statusLine": None}, {"statusLine": "odd"}):
            self.assertEqual(I.without_ours(other), other)

    def test_one_that_somebody_has_added_to_is_theirs(self):
        plain, around = (I.status_line(I.with_ours(before)) for before in ({}, settings("~/bin/line.sh")))
        for command in (plain + " | cut -c1-40", around + " | cut -c1-40", around + ";date", "FOO=1 " + around, plain + " $LINE",
                        "echo $(%s)" % plain, "sh -c %s" % shlex.quote(around)):
            self.assertIsNone(I.inside(command), command)
            self.assertEqual(I.with_ours(settings(command)), settings(command))
            self.assertEqual(I.without_ours(settings(command)), settings(command))


class Installing(Mac):
    def test_repair_and_diagnostics_preserve_mac_only_mode(self):
        path = self.path("Library/LaunchAgents/local.pipnik.feeder.plist")
        self.write(path, plistlib.dumps({"EnvironmentVariables": {"PIPNIK_MAC_ONLY": "1"}}).decode())
        self.assertIn("Keeping Mac-only", self.pipnik("install"))
        self.assertIn("Mac-only mode is on", self.pipnik("doctor", status=1))
        self.assertNotIn("The display itself", self.pipnik("set"))

    def test_there_and_back(self):
        before = '{\n    "model": "opus",\n    "statusLine": {"type": "command", "command": "~/bin/line.sh"}\n}'
        self.write(self.settings, before)
        said = self.pipnik("install", "--yes")
        self.assertIn("no board found", said.lower())
        self.assertEqual(self.read("calls").splitlines()[-1].split()[:2], ["bootstrap", "gui/%d" % os.getuid()])
        # What launchd is told to run is there, and so is everything that it needs.
        with open(self.path("Library/LaunchAgents/local.pipnik.feeder.plist"), "rb") as f:
            agent = plistlib.load(f)
        self.assertTrue(agent["KeepAlive"] and agent["RunAtLoad"])
        self.assertEqual(agent["ProgramArguments"][1:], [self.path(".local/share/pipnik/pipnik.py"), "run"])
        self.assertEqual(agent["EnvironmentVariables"]["PATH"].split(":")[0], self.path("bin"))  # where claude is
        self.assertEqual(self.pipnik("--version", program=agent["ProgramArguments"][1]), "pipnik %s\n" % VERSION)
        command = subprocess.run([self.path(".local/bin/pipnik"), "--version"], capture_output=True,
                                 env={"HOME": self.home, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(command.stdout, b"pipnik %s\n" % VERSION.encode())
        self.assertEqual(I.inside(I.status_line(json.loads(self.read(".claude/settings.json")))), "~/bin/line.sh")
        self.assertEqual(self.read(".claude/settings.json.before-pipnik"), before)

        self.pipnik("uninstall", program=self.path(".local/share/pipnik/pipnik.py"))  # it can take itself away
        self.assertEqual(json.loads(self.read(".claude/settings.json")), json.loads(before))
        left = sorted(name for _, _, files in os.walk(self.home) for name in files)
        self.assertEqual(left, ["calls", "claude", "codex", "ioreg", "launchctl", "settings.json"])

    def test_an_update_leaves_nothing_old_behind(self):
        self.write(self.path(".local/share/pipnik/from_before.py"), "")
        self.write(self.path(".local/share/pipnik/esptool/pyvenv.cfg"), "")
        self.pipnik("install", "--yes")
        there = os.listdir(self.path(".local/share/pipnik"))
        self.assertIn("esptool", there)
        self.assertEqual(sorted(name for name in there if "." in name),
                         sorted(name for name in os.listdir(HOST) if name.endswith(".py")))

    def test_settings_that_are_a_link_stay_one(self):
        self.write(self.path("dotfiles/claude.json"), '{"note": "für später"}')
        os.symlink("../dotfiles/claude.json", self.settings)
        self.pipnik("install", "--yes")
        self.assertTrue(os.path.islink(self.settings))
        self.assertIn('"note": "für später"', self.read("dotfiles/claude.json"))
        self.assertIn(OURS, self.read("dotfiles/claude.json"))

    def test_settings_keep_their_looks_and_stay_private(self):
        for indent in ("    ", "\t", "  "):
            before = json.dumps({"model": "opus", "env": {"KEY": "secret"}}, indent=indent) + "\n"
            self.write(self.settings, before)
            os.chmod(self.settings, 0o600)
            self.pipnik("install", "--yes")
            self.assertIn(OURS, self.read(".claude/settings.json"))
            for name in (self.settings, self.settings + ".before-pipnik"):
                self.assertEqual(os.stat(name).st_mode & 0o777, 0o600)
            self.pipnik("uninstall")
            self.assertEqual(self.read(".claude/settings.json"), before)

    def test_settings_that_make_no_sense_are_left_alone(self):
        self.write(self.settings, '{"model": "opus",}')
        said = self.pipnik("install", "--yes")
        self.assertIn("Cannot make sense of ~/.claude/settings.json", said)
        self.assertEqual(self.read(".claude/settings.json"), '{"model": "opus",}')
        self.pipnik("uninstall")
        self.assertEqual(self.read(".claude/settings.json"), '{"model": "opus",}')

    def test_nothing_goes_while_the_status_line_cannot(self):
        """It would call a script that is gone, and nobody would remember what was there before."""
        before = json.dumps(settings("~/bin/line.sh"), indent=2) + "\n"
        self.write(self.settings, before)
        self.pipnik("install", "--yes")
        during = self.read(".claude/settings.json")
        there = sorted(os.walk(self.home))
        for damage, says in (((lambda: self.write(self.settings, during + "oops")), "Extra data"),
                             ((lambda: self.write(self.settings, during.replace(OURS, OURS + " |"))), "somebody has added to it"),
                             ((lambda: os.chmod(os.path.dirname(self.settings), 0o500)), "Permission denied")):
            damage()
            said = self.pipnik("uninstall", status=1)
            self.assertIn("So Pipnik stays", said)
            self.assertIn(says, said)
            os.chmod(os.path.dirname(self.settings), 0o700)
            self.assertEqual(sorted(os.walk(self.home)), there)
            self.write(self.settings, during)
        self.assertNotIn("bootout", self.read("calls").splitlines()[-1])
        self.pipnik("uninstall")
        self.assertEqual(self.read(".claude/settings.json"), before)

    def test_settings_that_cannot_be_changed(self):
        self.write(self.settings, "{}")
        os.chmod(os.path.dirname(self.settings), 0o500)  # like those that Nix looks after
        said = self.pipnik("install", "--yes")
        os.chmod(os.path.dirname(self.settings), 0o700)
        self.assertIn("Cannot change ~/.claude/settings.json: Permission denied", said)
        self.assertIn('"statusLine": {', said)  # what to put there by hand
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.settings))), ["projects", "settings.json"])  # nothing half done

    def test_settings_that_change_before_the_answer(self):
        def sure(question):
            self.write(self.settings, '{"model": "sonnet"}')  # by Claude Code, while the question is on the screen
            return True

        self.write(self.settings, '{"model": "opus"}')
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": os.path.dirname(self.settings)}), mock.patch("builtins.print"):
            self.assertTrue(I.join_status_line(sure))
        self.assertEqual(json.loads(self.read(".claude/settings.json"))["model"], "sonnet")
        self.assertEqual(self.read(".claude/settings.json.before-pipnik"), '{"model": "sonnet"}')

    def test_where_things_are_is_only_said_once(self):
        def variables():
            with open(self.path("Library/LaunchAgents/local.pipnik.feeder.plist"), "rb") as f:
                told = plistlib.load(f)["EnvironmentVariables"]
            return {name: told[name] for name in told if name != "PATH"}

        told = {"CODEX_HOME": self.path("my/codex"), "CLAUDE_BIN": self.path("bin/claude")}
        self.pipnik("install", "--yes", **told)
        self.assertEqual(variables(), told)
        self.assertIn("it knows from you: CLAUDE_BIN, CODEX_HOME", self.pipnik("doctor", status=1))
        self.assertIn("it goes by another CODEX_HOME than this terminal", self.pipnik("doctor", status=1, CODEX_HOME="/other"))
        self.pipnik("install", "--yes")  # such as for an update
        self.assertEqual(variables(), told)
        self.pipnik("install", "--yes", CODEX_HOME="")
        self.assertEqual(list(variables()), ["CLAUDE_BIN"])

    def test_its_memory_stays_where_it_is(self):
        first, other = {"XDG_STATE_HOME": self.path("first")}, {"XDG_STATE_HOME": self.path("other")}
        self.pipnik("install", "--yes", **first)
        for i, env in enumerate((first, other, {})):
            self.pipnik("set", "name", "Zoe%d" % i, **env)  # from the folder with the source...
            self.assertIn("Zoe%d" % i, self.read("first/pipnik/settings.json"))
            command = I.status_line(json.loads(self.read(".claude/settings.json")))
            details = json.dumps({"session_id": str(i), "cost": {"total_api_duration_ms": 1}}).encode()
            subprocess.run(command, shell=True, input=details, env=dict(env, HOME=self.home, PATH="/usr/bin:/bin"),
                           capture_output=True, check=True)
            self.assertEqual(len(json.loads(self.read("first/pipnik/claude.json"))["sessions"]), i + 1)
            self.pipnik("install", "--yes", **env)  # ...and an update changes nothing about it
        self.assertEqual(sorted(os.listdir(self.home)), [".claude", ".codex", ".local", "Library", "bin", "calls", "first", "loaded"])
        self.assertIn("rm -r ~/first/pipnik", self.pipnik("uninstall", **other))
        self.assertIn("Zoe2", self.read("first/pipnik/settings.json"))
        self.pipnik("uninstall", "--everything", **first)
        self.assertFalse(os.path.exists(self.path("first/pipnik")))

    def test_it_moves_along_to_another_claude(self):
        before = json.dumps(settings("~/bin/line.sh"), indent=2) + "\n"
        other = self.path("work/settings.json")
        self.write(self.settings, before)
        self.write(other, "{}\n")
        self.pipnik("install", "--yes")
        said = self.pipnik("install", "--yes", CLAUDE_CONFIG_DIR=self.path("work"))
        self.assertIn("The status line in ~/.claude/settings.json is as it was before", said)
        self.assertEqual(sorted(os.listdir(self.path(".claude"))), ["projects", "settings.json"])
        self.assertEqual(self.read(".claude/settings.json"), before)
        self.assertIn(OURS, self.read("work/settings.json"))
        said = self.pipnik("install", "--yes", CLAUDE_CONFIG_DIR=self.path("home"))
        self.assertIn("The status line in ~/work/settings.json is as it was before", said)
        self.pipnik("install", "--yes", CLAUDE_CONFIG_DIR=self.path("work"))
        # Whichever of them this terminal goes by, it is gone from both.
        self.write(self.settings, json.dumps(I.with_ours(json.loads(before))))
        self.pipnik("uninstall", CLAUDE_CONFIG_DIR=self.path("third"))
        self.assertEqual((json.loads(self.read(".claude/settings.json")), json.loads(self.read("work/settings.json"))), (json.loads(before), {}))
        self.assertEqual(os.listdir(self.path("work")), ["settings.json"])

    def test_a_command_of_that_name_that_leads_elsewhere(self):
        self.write("tools/pipnik", "something else\n")
        os.makedirs(self.path(".local/bin"))
        os.symlink(self.path("tools/pipnik"), self.path(".local/bin/pipnik"))
        self.pipnik("install", "--yes")
        self.assertEqual(self.read("tools/pipnik"), "something else\n")
        self.assertIn(".local/share/pipnik/pipnik.py", self.read(".local/bin/pipnik"))

    def test_the_way_to_use_the_command(self):
        self.assertIn("open a new terminal", self.pipnik("install", "--yes"))
        path = self.path("bin") + ":" + self.path(".local/bin") + ":/usr/bin:/bin:/usr/sbin:/sbin"
        self.assertNotIn("terminal", self.pipnik("install", "--yes", PATH=path))

    def test_nothing_of_yours_changes_without_a_yes(self):
        self.write(self.settings, '{"model": "opus"}')
        said = self.pipnik("install")
        self.assertIn('"statusLine": {', said)  # what to put there by hand
        self.assertEqual(self.read(".claude/settings.json"), '{"model": "opus"}')
        self.assertFalse(os.path.exists(self.settings + ".before-pipnik"))

    def test_launchd_that_will_not(self):
        self.program("launchctl", 'echo "Bootstrap failed: 5"; exit 1')
        self.assertIn("Bootstrap failed: 5", self.pipnik("install", "--yes", status=1))

    def test_what_was_achieved_stays_unless_told_otherwise(self):
        history = self.path(".local/state/pipnik/history.json")
        self.write(history, "{}")
        menu = self.path(".local/state/pipnik/menu.json")
        self.write(menu, "{}")
        self.assertIn("rm -r ~/.local/state/pipnik", self.pipnik("uninstall"))
        self.assertTrue(os.path.exists(history))
        self.assertFalse(os.path.exists(menu))
        self.pipnik("uninstall", "--everything")
        self.assertFalse(os.path.exists(os.path.dirname(history)))


if __name__ == "__main__":
    unittest.main()
