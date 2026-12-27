# Pipnik

**A little spaceship for your desk. It shows how much is left of your Claude and ChatGPT plans, what your
agents are up to, and when one of them needs you. [Fly it in your browser](https://hospadam.github.io/pipnik/).**

![Three rockets at night. The cloud under the first is dark, under the second it glows orange, under the third blue](case/guide/trio.jpg)

*Nothing is running, agents are working, one of them needs you. The picture is computer-made: nobody has
printed this version of the [rocket](case/README.md) yet. The display works with or without it.*

<img align="right" width="215" src="docs/flight.gif" alt="A rocket on its pad takes off when an agent starts, gets a deck for each project, stops everything to say that one needs input, passes the Moon, and lands again">

Pipnik lives in your Mac menu bar and works with Claude Code and Codex.
[Start on your Mac](#set-it-up) without any hardware, or add a USB display to see a
rocket cockpit flown by Pip, a robot cat.

- **Your plans are the fuel.** Every limit, in percent, with the time until it resets. If you are going to
  run out before that, it says when.
- **Your agents are on board.** When one starts, the rocket lifts off, and every project gets a deck with a
  kitten at work. The longer they take, the further out you get: the Moon, Mars, Jupiter, Saturn.
- **NEEDS INPUT fills the screen** when an agent waits for your approval or an answer, until you have dealt
  with it. Press the button, and its app comes to the front.
- **Pip keeps you company.** It gains levels, hats and badges as your agents finish their work, tells you
  what got done while you were away, and has a game and a crystal ball for while you wait.

If you add a screen, use either display on its own or print a [rocket](case/README.md) for the small board or a
[Solo desk stand](case/terminal/solo/README.md) for the larger touchscreen.
Both use USB for power and data. No soldering, Wi-Fi or separate Pipnik account needed.

<br clear="right">

![Twelve screens: on the pad, lift-off, four agents running, arriving at Mars, needs input, landed, usage, today, badges, Tower, the crystal ball and a party](docs/screens.png)

## Pip in the Mac menu bar

Click the cat in your menu bar to see **how much you have left**, when each limit resets,
and how many agents are working. An exclamation point means an agent needs you. If Pip
recognizes the app, you can bring it to the front with one click. You still give the answer.

<p>
  <img width="47%" src="docs/menu-overview.png" alt="Light mode with two agents working, remaining Claude and OpenAI limits, reset times and daily activity">
  <img width="47%" src="docs/menu-pet.png" alt="Dark mode with Pip smiling and surrounded by hearts after a click">
</p>

*Sample activity in light and dark mode. Click Pip to get the purr engines going.*

Pip wears the same coat and earned hats as on your display. Hover over an unlocked coat
in **Settings** to try it on, then click to keep it. The party button sends fireworks to
your display. Unplug the display and the menu still tracks activity on your Mac.

[Build and install Pipnik Setup](mac/README.md#local-build) to get the menu app. The
Terminal installer sets up the helper and firmware only.

## Choose a display

| Board | Screen | Controls | Case |
|---|---|---|---|
| [Waveshare ESP32-C6-LCD-1.47](https://www.waveshare.com/esp32-c6-lcd-1.47.htm) | 172 × 320 | BOOT button | [Rocket](case/README.md) (board without pin headers) |
| [Hosyond ESP32-S3 ES3C35P](https://www.lcdwiki.com/3.5inch_ESP32-S3_Display) | 320 × 480 | Capacitive touch | [Solo](case/terminal/solo/README.md) |

Choose the standard Waveshare. Its *Touch* variant has different hardware. For the Hosyond,
check for the ES3C35P board and ST77922 controller. [See the larger cockpit and Today page](docs/hosyond.png).

## Set it up

Run Pipnik on each Mac you use. Sign in to [Claude Code](https://code.claude.com/docs) 2.1.145 or later,
the [Codex CLI](https://learn.chatgpt.com/docs/codex/cli), or both. Plan limits require a
subscription. With an API key, the other features still work.

### Start with Pipnik Setup

1. Open **Pipnik Setup.dmg** and double-click **Pipnik Setup**.
2. Choose **Mac only** for the menu bar app. To pair a display running Pipnik, plug it in
   with a USB-C **data** cable and choose **Mac + display**.
3. Click **Continue** to see which coding tools Pip found. Claude Code status line updates
   are optional and preserve an existing command.
4. Click **Install on Mac** or **Install & Connect**. Look for the cat in your menu bar.

The helper starts at login. To reopen the menu app automatically too, turn on
**Settings → Open menu app at login**. Run Setup again to switch modes, update or uninstall.
Your preferences and progress carry over.

Setup bundles Python and leaves the display firmware alone. It targets Apple silicon Macs running
macOS 13 or later. The installer is currently a [local build](mac/README.md). There is no public
DMG download yet.

### Flash a factory board from GitHub

To build the current firmware, use Python 3.10 or later and run these commands in Terminal.
The first build downloads the board toolchain.

```bash
git clone https://github.com/hospadam/pipnik.git
cd pipnik
python3 -m venv .venv
.venv/bin/pip install platformio
```

Connect one board and run **one** command for your model. Confirming the first flash replaces
the factory demo. USB alone cannot identify the display on a fresh board.

| Board | Install the Mac helper and firmware |
|---|---|
| Waveshare | `./install.sh --board waveshare --build` |
| Hosyond | `./install.sh --board hosyond --build` |

For the original Waveshare release, `./install.sh` alone downloads the released firmware.
The offline screen requires the newer firmware built from this checkout.

**Updating an existing display?** The helper recognizes both models once they run Pipnik.
If the installed firmware has the same version number, setup skips flashing. To get the latest
screen changes, run `python3 host/pipnik.py flash --build` from the repository after the
PlatformIO setup above. This keeps the display's saved settings.

### On USB power alone

Pip shows **Offline** at startup or after 45 seconds without updates. Tap the Hosyond screen
or press the Waveshare button to play Tower. The clock appears after the Mac first sets it.
Live pages return automatically when the helper reconnects.

### Check the connection

```bash
pipnik demo tour     # everything that the display can do, in a minute
pipnik doctor        # checks everything, and says what to do if something is wrong
```

If that says `command not found`, your terminal [has to be told about it](docs/manual.md#commands) first.

No board yet? [The one in your browser](https://hospadam.github.io/pipnik/) runs the same firmware. You can also
set everything up already, look at your numbers with `pipnik status`, and run `pipnik flash` once the board is
there.

## Using it

Tap anywhere on the Hosyond screen or press BOOT on the Waveshare.

| Control | Action |
|---|---|
| Press | The next page: usage, today, badges, Tower, crystal ball. On NEEDS INPUT, the agent's app |
| Press twice | Brightness |
| Hold | Turn the picture |

| Waveshare light | Meaning |
|---|---|
| Blinks blue | An agent needs you |
| Flickers orange | Agents are running |
| Blinks green three times | An agent has finished |
| Amber, or pulsing red | A limit is at 75 %, or at 90 % |

```bash
pipnik set                              # all settings; `pipnik set name Mochi` changes one
make deploy && pipnik party "Shipped!"  # fireworks
pipnik uninstall                        # removes it, but keeps Pip's level in case you come back
```

[The manual](docs/manual.md) has the rest.

## What it knows, and whom it tells

It tells nobody but the display, over the USB cable. The display has its Wi-Fi off and keeps no data of
yours.

- **Claude's limits** come from the newer of Claude Code's local usage cache and its status line.
- **OpenAI's limits** come from the Codex CLI, which asks OpenAI for them, signed in as you. Pipnik has it do
  that every three minutes, unless nobody has been at the Mac for two hours.
- **What agents are up to** comes from `claude agents`, and for Codex from its session logs and the commands
  that it has running. Only folder names, states and times are used, never what was said.

Pipnik has no use for passwords, keys or tokens: Claude Code and Codex sign in by themselves. It sends no
statistics to anyone, and only goes online itself when you set it up or update it: for the firmware, which it
gets from this repository, and for the program that writes it to the board, which it gets from its maker.
[How it works](docs/how-it-works.md) names every file that is read or written.

## Print a case

Both cases are optional prototypes. The pictures are renders. Print the fit tests before the full case.

### Solo for the Hosyond 3.5-inch touchscreen

<img align="right" width="220" src="case/terminal/solo/solo.png" alt="Cream Solo touchscreen enclosure held upright in a dark blue desk dock">

Solo uses three printed pieces. The front and back slide into a dock that holds the screen
at a 14° tilt without screws or glue. A straight USB-C cable runs down through the shell
and [under the stand](case/terminal/solo/underside.png) to exit at the back.

- [Download the Bambu Studio P1S project](case/terminal/solo/Pipnik-Solo-P1S.3mf?raw=true)
- [Get the individual STL files](case/terminal/solo/print/)
- [Read the fit checks and assembly guide](case/terminal/solo/README.md)

Start with plate 1 for a 30-minute fit check. The shell and dock together take about
6 hours 22 minutes and 185 g of PLA on the included P1S profile. One spool works for all three plates.

<br clear="right">

### The rocket

[The case](case/README.md) has ten printed parts that hook, slide and twist into each other, without glue,
screws or supports. The light of the board shines into the cloud, and squeezing the fins presses the button.
Everything fits in the computer, but nobody has printed this version yet. If you do,
[please tell](https://github.com/hospadam/pipnik/issues/new/choose) how it went.

## Taking part

Bug reports, photos of your Pipnik and pull requests are all welcome. The firmware also runs on the Mac and in
the browser, so you can draw every screen and run every test without a board.
[CONTRIBUTING.md](CONTRIBUTING.md) says how, and where help would make the biggest difference.

## Thanks

To the people behind [LovyanGFX](https://github.com/lovyan03/LovyanGFX),
[ArduinoJson](https://arduinojson.org), [Arduino for the ESP32](https://github.com/espressif/arduino-esp32),
[pioarduino](https://github.com/pioarduino/platform-espressif32) and
[esptool](https://github.com/espressif/esptool), without which this would have taken years.
[Their licences](docs/third-party.md).

Pipnik is a hobby project under the [MIT licence](LICENSE), firmware, program and rocket alike. It is not
made, endorsed or supported by Anthropic, OpenAI or Waveshare. Claude and Claude Code are trademarks of
Anthropic, ChatGPT and Codex of OpenAI.
