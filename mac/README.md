# Pipnik Setup

For a display with Pipnik firmware already installed, open **Pipnik Setup.dmg**, double-click
**Pipnik Setup**, connect one display with a USB data cable and click **Install & Connect**.
The app checks for Pipnik firmware before installing the helper. It never flashes the board.
Run it again to update, pair a second display separately or uninstall. The Claude Code status
line option is opt-in and preserves an existing command.

Setup installs a private Python runtime and the helper under `~/.local/share/pipnik`, a
command under `~/.local/bin` and the login item `~/Library/LaunchAgents/local.pipnik.feeder.plist`.
Eject the disk image after setup. Uninstall keeps settings and progress.

## Local build

On an Apple silicon Mac with Xcode, Python 3 and a recent uv, run from the repository root

```sh
python3 mac/build.py
python3 -B tests/test_setup.py
```

The build uses uv's standalone CPython 3.13.18 and targets macOS 13 or newer.
The bundle test uses a temporary home, a simulated display and a stand-in for launchctl.
The local image in `mac/out/Pipnik Setup.dmg` is for testing. The app uses an ad hoc
signature by default. Public downloads need Developer ID signing and notarization.
