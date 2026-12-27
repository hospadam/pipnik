# Taking part

Pipnik is a hobby project, so answers may take a few days. All of this is welcome:

- **Printing the rocket.** Nobody has printed the present version, so every measurement helps, and so does a
  photo of one that works. [Tell how it went](https://github.com/hospadam/pipnik/issues/new/choose).
- **Trying it on your Mac.** It was made on one, with macOS 27. `pipnik doctor` prints what is worth knowing in
  a report, without the names of your projects.
- **[Linux](#linux-and-windows)**, which it does not run on yet.
- **[Other boards](#other-boards)**, and other agents than Claude Code and Codex.
- **New things for Pip to do.** A planet, an answer for the crystal ball, a hat. For anything larger, please
  open an issue first, so that nobody does the same work twice.

## What is where

| Folder | What is in it |
|---|---|
| `firmware/src/` | What runs on the board. [How it is divided up](docs/how-it-works.md#the-firmware) |
| `firmware/sim/` | The emulator, which runs the same code on the Mac |
| `host/` | What runs on the Mac, `pipnik.py` first of all |
| `mac/` | [Finder setup app and local disk image build](mac/README.md) |
| `tests/` | Tests for the displays, Mac helper and installer |
| `scripts/` | `test.sh` runs all of them, `preview.py` draws the screens, `codex.py` checks what Pipnik makes of Codex |
| `case/` | The rocket, its design and the guide to building it |
| `web/` | [The web page](https://hospadam.github.io/pipnik/), in which the firmware runs as WebAssembly |

The code calls the display a *meter*, which is all that it was at first.

## The firmware, without a board

It takes Apple's compiler (`xcode-select --install`), and [PlatformIO](https://platformio.org), which needs
Python 3.10 or later for the board:

```bash
python3 -m venv .venv && .venv/bin/pip install platformio
```

Then the emulator can draw every screen, with a clock that can be wound forward:

```bash
scripts/preview.py                   # every screen, to firmware/sim/out
scripts/preview.py ask busy          # just these
scripts/preview.py --film busy       # one as a strip of frames, to see it move
scripts/preview.py --hats            # Pip in every hat and coat
scripts/preview.py --docs            # the picture and the film in the README; takes ffmpeg
```

The situations are in `host/demo.py`. If you change what a screen shows, please have a look at all of them:
upright and on its side, with one account and with two, with names that are too long.

## The web page

It runs the firmware as well, and a Mac that is made up (`web/page/mac.js`). Building it takes the C++ compiler
of Zig, and `web/build.py` says how to get that:

```bash
web/build.py --serve                 # builds it, and shows it at http://localhost:8000
node --test web/test.mjs             # flies it without the page; takes Node 20 or later
```

GitHub does the same with every pull request, and publishes what is in `main`. The rocket in it is three
pictures, which `case/pictures.py` draws with [Blender](https://www.blender.org).

## Tests

```bash
scripts/test.sh
```

That takes a few seconds. It runs everything with both the Python that comes with macOS (3.9) and yours. The
tests of the display run the real firmware in the emulator, and those of the installer have a Mac of their own
in a temporary folder, so neither touches your board or your settings. The emulator also gives up at the first
step outside of its memory, and says where that was. The board would go on with whatever is there.

```bash
scripts/codex.py
```

This one is for after an update of Codex, and for changes to how agents are watched. What Pipnik goes by there
is not documented, so it has the Codex on your Mac go through everything that matters, with a stand-in for the
model. That takes a minute, but no account, and it leaves your own sessions alone.

## On your own display

```bash
host/pipnik.py flash --build         # builds the firmware and puts it on the board
./install.sh                         # brings the program that feeds it up to date
~/.local/bin/pipnik run -v           # shows every message; stop the one in the background first
```

`pipnik demo NAME` shows any of the situations on the real thing, and `pipnik shot` saves what is on its screen.

## How things are done here

- **The program needs nothing but Python 3.9** and its standard library. That is why it can be installed with
  one command, and why it still works after the next update of macOS.
- **It never touches a credential, and never looks at what was said.** Whatever cannot be found out without
  that is left out.
- **NEEDS INPUT has to be true.** People walk over because of it. If in doubt, it stays quiet.
- **It must not get in the way.** Whatever is slow happens in the background, and whatever fails is said once,
  in the log.
- Comments say why, not what. Names and messages are in plain words, and tests are named after what is true when
  they pass.
- Messages between the two are described in [protocol.md](docs/protocol.md) and in `Feeder.message`. Whatever is
  added has to be optional, as people update one side before the other.

## Linux and Windows

The display does not care what is at the other end of the cable, and most of the program does not either. What
only a Mac has is in few places:

| | Now | On Linux, perhaps |
|---|---|---|
| Finding the board, `device.find_ports` | `ioreg` | `/dev/serial/by-id` |
| Starting at login, `installer.py` | launchd | a systemd user service |
| Whether anyone is there, `focus.idle_seconds` | `ioreg` | the desktop's idle time; `None` if it is not known |
| Bringing an app to the front, `focus.open_agent` | `open` | depends on the desktop; `None` if there is no way |
| Sounds, `sounds.play` | `afplay` | `paplay` |
| 12 or 24-hour clock, `feeder.clock_hours` | `defaults` | the locale |

Windows takes more, as its serial ports and sockets work differently.

## Other boards

The C6 and S3 share the application and USB protocol. The build selects the board driver in
`firmware/src/board.h` and the native resolution in `geometry.h`. The S3 uses `hosyond.cpp`
for QSPI and touch. Build both with `pio run -d firmware -e c6-lcd-147 -e s3-lcd-320x480`.
Use `scripts/preview.py --hosyond` to preview the 320 × 480 layouts. The original 172 × 320
layouts are the default.

## A new version

For whoever has the keys:

1. The number is in `host/version.py` and in `firmware/src/app.cpp`; a test makes sure that they agree.
2. Say what is new in [CHANGELOG.md](CHANGELOG.md).
3. `git tag v1.2.3 && git push origin v1.2.3`. GitHub then runs the tests, builds the firmware and makes a
   release with it, which is where `pipnik flash` gets it from.
