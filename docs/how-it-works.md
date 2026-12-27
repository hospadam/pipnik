# How it works

```
Claude Code ── status line ──────────────> claude.json ─┐
            ── local usage cache ───────────────────────┤
            ── `claude agents --json` ──────────────────┤
                                                        ├──> feeder ──── USB ───> display
Codex CLI   ── `codex app-server`, for the limits ──────┤   (pipnik run)    one line of JSON
            ── its logs and processes, for the agents ──┘                   every few seconds
```

- **The display** (`firmware/`) holds no credentials and never switches its Wi-Fi on. It draws whatever the
  feeder sends, and counts down reset times on its own between updates. It would work just as well with
  something else at the other end: [what they say to each other](protocol.md).
- **The feeder** (`host/`) runs on the Mac, started by launchd. It sends an update whenever something
  changes, and at least every 10 seconds. It is written in Python with nothing but its standard library, and
  the `pipnik` command is the same program.

## Where the numbers come from

**Claude's limits.** Pipnik compares the timestamps of two local readings. Claude Code can save
account-wide usage in `~/.claude.json` even when no terminal status line runs. Pipnik checks that the
cached account matches the signed-in account and uses the five-hour and weekly percentages. A limit
specific to one model does not represent the whole plan.

Claude Code also sends limits to its [status line](https://code.claude.com/docs/en/statusline).
`host/statusline.py` saves new readings and passes the session details to any existing status line.
Pipnik uses the newer reading and hides percentages after five hours without an update.

**OpenAI's limits.** The feeder starts [`codex app-server`](https://learn.chatgpt.com/docs/app-server)
every 3 minutes, asks it for `account/rateLimits/read`, and stops it again. Codex gets the answer from OpenAI,
which it also tells that Pipnik asked. It signs in by itself; the feeder never sees a token. When nobody has
been at the Mac for two hours, the feeder stops asking.

**What Claude's agents are up to** comes from
[`claude agents --json`](https://code.claude.com/docs/en/agent-view), which covers terminal sessions,
background agents and apps that run Claude Code for you. The feeder asks when a file in `~/.claude/sessions`
has changed, and every 10 seconds anyway.

**What Codex's agents are up to** has no such command, so the feeder follows the session logs in
`~/.codex/sessions`. It only looks at what begins or ends a turn, asks you something, or has a command run. As
long as a Codex has the log open, a turn that has not ended is still going on.

The logs do not say when Codex waits for your approval, so that has to be worked out. Codex gives a command 10
seconds to report back, if only to say that it is still at it, and a script 30, unless the agent has chosen
another time. While it waits for you, it stops that clock. Without you, hardly anything is ever late: of 14,000
commands and scripts in real logs, not one was by more than a second. So one that is more than 3 seconds late
waits for you, unless a hook of yours is still running. A command that asks to leave the sandbox is suspicious
from the start, and does so if there is no process of it after 3 seconds. Either way, Pipnik looks twice
before it says so, and only believes it for as long as that Codex is there.

None of that is documented, so an update of Codex could break it. `scripts/codex.py` finds out: it has the
real Codex go through 40 situations, with a stand-in for the model, and compares what Codex says of itself
with what Pipnik makes of it.

**When a limit will run out** (`host/pace.py`) is worked out from how fast it went up over the last fifth of
its window: an hour for a 5-hour limit, a day and a half for a weekly one. Until there is that much to go on,
the average since the window began has to do.

**Pip's level, the badges and the day's totals** (`host/companion.py`, `host/badges.py`) come from adding up
what the agents did for as long as the feeder has been watching.

**Whether you are there, and which app an agent is in** (`host/focus.py`), come from macOS: how long ago the
keyboard, mouse or trackpad was last used (not what for), and the list of running programs. Neither takes a
privacy permission. In a terminal, one Codex in the background does the work for all its windows, so which
window an agent belongs to is guessed from the folder.

## What is read, and what is written

Only folder names, states and times of agents are used, never what was said. Folder names, counts and
percentages go to the display over the cable, and to nobody else.

| Read | For |
|---|---|
| `~/.claude.json` | Account IDs for a local match, usage timestamp, account-wide percentages and reset times |
| What Claude Code passes to its status line | Limits, and the name of the model for the line itself |
| The output of `claude agents --json` | Agents |
| `~/.claude/sessions/*.json` | Since when an agent has been in its present state |
| `~/.codex/sessions/**/*.jsonl` | Agents |
| Which of those files Codex has open, what processes it has started, and in which folders | Whether a turn is still going on, and whether it waits for approval |
| `~/.claude/settings.json` | Whether the status line is set up, and nothing else in it; only by `install`, `doctor` and `uninstall` |
| The list of programs and USB devices, idle time, 12 or 24-hour clock | See above |

| Written | What it is |
|---|---|
| `~/.local/share/pipnik/` | The program, and esptool if you have none |
| `~/.local/bin/pipnik` | The command |
| `~/Applications/Pipnik.app` | The optional menu bar app installed by Pipnik Setup |
| `~/.local/state/pipnik/menu.json` | Local usage, activity counts, preferences, display model and the name of the app waiting for input. Removed on uninstall. |
| `~/.local/state/pipnik/` | `settings.json`; the latest limits in `claude.json`, and what each of the last 40 sessions said of them; Pip's memory in `history.json`: counts, durations, and the ids of the agents that are running or have finished; `pace.json`; in `devices.json` the serial number of your display; and `feeder.sock`, through which commands ask the feeder for the cable |
| `~/Library/LaunchAgents/local.pipnik.feeder.plist` | What starts the feeder at login |
| `~/Library/Logs/pipnik.log` | Its log, emptied when it gets longer than a megabyte |
| `~/.claude/settings.json` | The status line, if you agree. A copy of the file as it was before is next to it until you uninstall Pipnik, for your eyes only, as there may be keys in it |

`CLAUDE_CONFIG_DIR`, `CODEX_HOME` and `XDG_STATE_HOME` are respected. `CLAUDE_BIN` and `CODEX_BIN` say which
`claude` and `codex` to use, if Pipnik finds the wrong ones. Set them when you run `./install.sh`, and it
remembers them, also for updates. `CODEX_BIN= ./install.sh` makes it forget one. Only `XDG_STATE_HOME` counts
just the first time, or else Pip would lose its memory.

The program is copied because macOS does not let what runs in the background read files under `~/Documents`
without asking. So after changing anything in `host/`, run `./install.sh` again.

## The cable

Only one program at a time can have the USB port. Commands such as `pipnik demo` ask the feeder for it over a
socket; the feeder lets go, waits until they are done, and takes it back.

The feeder only opens boards that have answered as a Pipnik before, so other ESP32 projects on the same Mac
are left alone. Any `pipnik` command that talks to a new board, `pipnik flash` first of all, introduces it.
If you flash or watch the port with something else, stop the feeder first:

```bash
launchctl bootout gui/$(id -u)/local.pipnik.feeder                                   # stop
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.pipnik.feeder.plist    # start
```

## The firmware

`model.cpp` decides what to show, `app.cpp` handles messages and the button, `tower.cpp` has the rules of the
game, and `oracle.cpp` the answers of the crystal ball. `ui*.cpp`, `buddy.cpp`, `badges.cpp` and `planets.cpp`
draw, with `draw.cpp` for the shapes and letters, and `main.cpp` is all that touches the hardware. So all but
`main.cpp` also runs [on the Mac](../CONTRIBUTING.md#the-firmware-without-a-board).

What went into it that may be of use to others with this board:

- **Flash.** The maker lists 4 MB (ESP32-C6FH4); the board that this was made with has 8 (ESP32-C6FH8). The
  firmware is built for 4, which runs on both.
- **Pins.** The ST7789 display is on MOSI 6, SCLK 7, CS 14, DC 15, RST 21 and backlight 22, with an offset of
  34 pixels. The WS2812 light is on GPIO 8, the BOOT button on GPIO 9.
- **The light** takes red, green, blue, rather than the usual green, red, blue; others have found it the other
  way round. If warnings glow green instead of amber or red, build with `-DLED_SWAP_RED_GREEN=0`.
- **Which way up it is** the board cannot tell: it has no motion sensor.
- **Speed.** The chip has no floating-point unit, and LovyanGFX's smooth shapes rely on one, so `draw.cpp` has
  its own in integers, and its own letters, which it writes straight to the frame. Sending a whole frame to
  the panel takes 22 ms, so only the rows that changed are sent, in the background while the next frame is
  drawn. Together that brought a frame from 45–110 ms to 13–30 ms.
- **Reading the screen back.** The panel's memory can be read over the wire it is written with, at up to 4 MHz
  and with 8 bits to skip first. That is what `pipnik shot` does, so it shows what really arrived.
- **USB.** The port drops what the Mac is too busy to pick up, so nothing that the display reports may matter
  only once: a badge is reported until the feeder has taken it off the list. The receive buffer is raised to
  4096 bytes; at the default of 256, the end of longer updates is lost without a word.
