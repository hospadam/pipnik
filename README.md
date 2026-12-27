# Pipnik

**A little spaceship for your desk. It shows how much is left of your Claude and ChatGPT plans, what your
agents are up to, and when one of them needs you. [Fly it in your browser](https://hospadam.github.io/pipnik/).**

![Three rockets at night. The cloud under the first is dark, under the second it glows orange, under the third blue](case/guide/trio.jpg)

*Nothing is running, agents are working, one of them needs you. The picture is computer-made: nobody has
printed this version of the [rocket](case/README.md) yet. The display works with or without it.*

<img align="right" width="215" src="docs/flight.gif" alt="A rocket on its pad takes off when an agent starts, gets a deck for each project, stops everything to say that one needs input, passes the Moon, and lands again">

Pipnik is a USB display for people who work with Claude Code and Codex. Its screen is the cockpit of a
rocket, flown by a robot cat called Pip.

- **Your plans are the fuel.** Every limit, in percent, with the time until it resets. If you are going to
  run out before that, it says when.
- **Your agents are on board.** When one starts, the rocket lifts off, and every project gets a deck with a
  kitten at work. The longer they take, the further out you get: the Moon, Mars, Jupiter, Saturn.
- **NEEDS INPUT fills the screen** when an agent waits for your approval or an answer, until you have dealt
  with it. Press the button, and its app comes to the front.
- **Pip keeps you company.** It gains levels, hats and badges as your agents finish their work, tells you
  what got done while you were away, and has a game and a crystal ball for while you wait.

It takes a $12 board, a USB cable and one command. No soldering, no Wi-Fi, no account, no API key.

<br clear="right">

![Twelve screens: on the pad, lift-off, four agents running, arriving at Mars, needs input, landed, usage, today, badges, Tower, the crystal ball and a party](docs/screens.png)

## What you need

- **The board:** a [Waveshare ESP32-C6-LCD-1.47](https://www.waveshare.com/esp32-c6-lcd-1.47.htm), about
  $12. Not the *Touch* one, which is a different board. If you want the rocket, take the version without
  pin headers. The [Hosyond 3.5-inch ESP32-S3](https://www.lcdwiki.com/3.5inch_ESP32-S3_Display)
  (ES3C35P, ST77922, 320×480) also works with a separate firmware build. Only the Waveshare fits the case.
- **A USB-C cable** that carries data, not only power.
- **A Mac.** Pipnik is made on macOS 27, and nobody has tried it on others yet. Help with
  [Linux](CONTRIBUTING.md#linux-and-windows) would be welcome.
- **[Claude Code](https://code.claude.com/docs) 2.1.145 or later, or the
  [Codex CLI](https://learn.chatgpt.com/docs/codex/cli), or both,** signed in with a plan. With an API key
  there are no limits to show; the rest works.

## Set it up

### If your display already runs Pipnik

On an Apple silicon Mac running macOS 13 or later, open the local **Pipnik Setup.dmg** and
double-click **Pipnik Setup**. Connect one display with a USB data cable and click **Install & Connect**.
The helper starts at login. Run setup once on each Mac you want to use. No Terminal or separate
Python installation is needed. [Build the local installer](mac/README.md).

On USB power alone, Pip shows **Offline** and offers a game of Tower. Live usage and activity
return automatically when the Mac helper connects.

### If your display needs firmware

Plug in the board, and then:

```bash
git clone https://github.com/hospadam/pipnik.git
cd pipnik
./install.sh
```

For the **Hosyond 3.5-inch** board, use these commands in the repository in place of the last line.
The first build needs Python 3.10 or later and downloads the ESP32-S3 toolchain.

```bash
python3 -m venv .venv
.venv/bin/pip install platformio
./install.sh --board hosyond
```

On the [larger screen](docs/hosyond.png), Pip gets a wider cockpit and the Today page shows daily runs by weekday.
Use one display at a time. The Mac recognizes either after setup. On the Hosyond, tap anywhere
for a button press, double-tap for two presses, or hold to rotate. To update the S3 from this checkout,
run `python3 host/pipnik.py flash --board hosyond`. Once Pipnik is running it identifies the board for updates. First-time setup defaults to Waveshare,
because USB alone cannot distinguish the models. If several boards are plugged in, give `flash` or
`install` the specific `--port` to write to.

It asks before it writes to the board, which replaces whatever is on there. It also asks before it adds
itself to Claude Code's status line to pick up usage after each answer.
Your existing status line keeps working. From then on Pipnik starts by itself. macOS may tell you
that `python3` can run in the background: that is it.

```bash
pipnik demo tour     # everything that the display can do, in a minute
pipnik doctor        # checks everything, and says what to do if something is wrong
```

If that says `command not found`, your terminal [has to be told about it](docs/manual.md#commands) first.

No board yet? [The one in your browser](https://hospadam.github.io/pipnik/) runs the same firmware. You can also
set everything up already, look at your numbers with `pipnik status`, and run `pipnik flash` once the board is
there.

## Using it

| The button | |
|---|---|
| Press | The next page: usage, today, badges, Tower, crystal ball. On NEEDS INPUT, the agent's app |
| Press twice | Brightness |
| Hold | Turn the picture |

| The light | |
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

## The rocket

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
