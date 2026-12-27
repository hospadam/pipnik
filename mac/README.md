# Pipnik Setup

Open **Pipnik Setup.dmg**, double-click **Pipnik Setup** and choose a mode.

- **Mac only** installs the menu app and helper without a board. The helper skips USB
  discovery. You can still see usage, activity, alerts and Pip’s progress.
- **Mac + display** pairs one display running Pipnik over a USB data cable. Setup checks the
  firmware before installation and never flashes a board.

Click **Continue**. Pip checks for Claude Code and Codex on your Mac. “Found” means the
tool is installed. Sign in to that tool and run a prompt to start tracking. You can finish
setup even if neither tool is installed. Adding Claude Code status line updates is optional
and preserves an existing command.

Choose **Install on Mac** or **Install & Connect**. Run Setup again to update, uninstall
or switch modes. To add a display later, select **Mac + display** and **Update & Connect**.
Your settings, badges and history stay with you.

Setup installs a private Python runtime and the helper under `~/.local/share/pipnik`, a
command under `~/.local/bin` and the login item `~/Library/LaunchAgents/local.pipnik.feeder.plist`.
Eject the disk image after setup. Uninstall keeps settings and progress.

## Pip in the menu bar

Setup opens the app after installation. Reopen it from your home folder’s Applications folder
(`~/Applications/Pipnik.app`). **Settings → Open menu app at login** is optional. Quitting
the menu app leaves the USB helper running.

- The bars show **remaining** usage. The time on the right is the next reset in Mac local time.
  Check the sync age if a provider hasn’t reported recently.
- When Pip shows an exclamation point, open the menu to switch to the waiting app if
  Pipnik can identify it. This brings the app forward without responding to the agent.
- Click Pip to pet the cat. In Settings, hover over a coat to preview it and click to save it.
  You can also rename Pip, choose accounts and turn on sounds. The party button sends
  fireworks over USB.
- With USB unplugged, the menu keeps showing Mac activity. If the helper stops updating
  for 30 seconds, the menu hides the readings and points you back to Setup.

The menu reads a local snapshot via `~/.local/share/pipnik/state/menu.json`. It includes
usage, activity counts, preferences and the name of the app awaiting input. It omits
project names, agent transcripts, USB serial numbers and credentials. The menu makes no
network requests and uses the installed Pipnik command for changes.

## Local build

On an Apple silicon Mac with Xcode, Python 3 and a recent uv, run from the repository root

```sh
python3 mac/build.py
python3 -B tests/test_setup.py
```

Open `mac/out/Pipnik Setup.dmg` and follow the steps above. If you installed the helper
from Terminal, choose **Update on Mac** or **Update & Connect** to add the menu app.

The build uses uv's standalone CPython 3.13.18 and targets macOS 13 or newer.
The bundle test uses a temporary home, a simulated display and a stand-in for launchctl.
The local image in `mac/out/Pipnik Setup.dmg` is for testing. The app uses an ad hoc
signature by default. Public downloads need Developer ID signing and notarization.
