# The manual

What the display shows, what its button and light do, and everything that can be set.
Something is wrong? `pipnik doctor` checks everything and says what to do; see also
[When something is wrong](#when-something-is-wrong).

- [On the screen](#on-the-screen) · [Pip](#pip) · [The button](#the-button) · [The light](#the-light)
- [Settings](#settings) · [Commands](#commands) · [Updating and removing](#updating-and-removing)
- [When something is wrong](#when-something-is-wrong) · [What it cannot know](#what-it-cannot-know)

## On the screen

**On the pad.** While nothing is running, the rocket waits on its launch pad, under a sky that goes by the
time of day. Your plans are its fuel: each account has a tank that shows what is left of the limit you have
used most, and when that will be full again. If it will run out before then at the pace you are going, an
amber "out in 3d" takes turns with that time. With only one account, each of its limits has a tank.

**In flight.** As soon as an agent runs, the rocket lifts off. Every project gets a deck, with how long its
agents have been going and a kitten in its account's colour. The longer the longest of them takes, the
further out you are: at the Moon after 10 minutes, Mars after 30, Jupiter after 75, and Saturn after 2 hours
and 10 minutes. Now and then somebody else passes the window. When the last agent is done, the rocket lands.

**Needs input.** When an agent needs you, a blue NEEDS INPUT screen takes over from everything else, naming
the project and whether it needs approval or has a question. It stays until you answer; after three minutes
Pip starts to hop and the light blinks faster. Press the button to bring the app that agent is in to the
front. If several are waiting, it shows the one that has waited longest, and how many more there are.

**Finished.** When an agent finishes and is ready for your next prompt, the light blinks green three times.
The kitten on its deck goes to sleep while others are still going, and on the pad the display says how many
are ready, with a white check mark at their accounts. That goes away when you send the agent another prompt
or close it.

**Usage.** One press away from the pad, with every limit in numbers: the percentage used in each window (for
example Claude's 5-hour session and its weekly limit), a bar, and the time until that window resets. The
white tick on each bar marks how much of the window's time has passed, so a bar that runs past its tick is
being spent faster than it refills. When a limit that was at 75 % or more resets, the display says so.

**Today.** One page further: how many runs were finished today, how long agents worked (added up over all of
them), the longest run, how long any of them was kept waiting for you, the last seven days, and how many
days in a row agents have finished something.

**Without the rocket.** It only flies upright and with Pip on board. Otherwise, or with
`pipnik set look plain`, the usage page is the one that stays, and while agents run a RUNNING screen shows
how many, in a turning ring with an arc for each account at work, and a line for every project. The light
then has no exhaust, only the warnings.

| Also | What it means |
|---|---|
| White check beside a name | An agent has finished and is ready for your next prompt |
| "LOW FUEL" | A limit is at 90 % or more |
| "3h ago" next to a name or under a tank | Those numbers were last refreshed that long ago |
| "Offline" | The display has power and is waiting for the Pipnik helper on a Mac |

Pip appears at startup and returns after 45 seconds without an update. Connect to a Mac running
Pipnik with a USB data cable. Live pages resume automatically. While offline, tap the Hosyond
screen or press the Waveshare button to play Tower. The clock appears after the first time sync
and keeps running while the display has power.

The screen dims when nobody has touched the Mac for 15 minutes and nothing is going on, and after two hours
even if something is. It goes to sleep with the Mac: dim after two minutes without a link, and dark after
half an hour. A press wakes it up for a moment.

## Pip

Pip works at its laptop while agents run (the more there are, the faster it types), waves when one needs you,
celebrates when one finishes, breaks into a sweat when a limit is nearly used up, and naps when you are away.
When nothing is going on it waits in its seat, or strolls about under the usage numbers, and sometimes has
something to say.

It gains levels as your agents finish runs, and with some of them comes a hat. If you come back after a
break, it tells you how many were finished in the meantime. A level or a badge from while you were away is
kept until you are there to see it.

**Badges.** There are twelve, on a page of their own, for things worth doing at least once. For those that
take a number of something, the page says how far you are:

| Badge | What for | Badge | What for |
|---|---|---|---|
| First run | an agent finished | Quick draw | answered an agent within 10 seconds |
| Full house | five agents at once | Busy bee | 25 runs in one day |
| Duet | two agents at once | On a roll | runs on five days in a row |
| Marathon | a run of more than an hour | Century | 100 runs |
| Night owl | a run finished between midnight and 5 am | Skyscraper | 20 floors in Tower |
| Early bird | a run finished between 5 and 8 am | Bullseye | 5 perfect floors in a row in Tower |

Three of the coats come with them: mint with the third badge, rose with the sixth and gold with all twelve.
Cloud, ginger and midnight are there from the start.

**Tower.** A small game for while the agents work. Pip flies from side to side with the next floor of a
building, and the button drops it. Whatever sticks out breaks off, so the floor after that is narrower; from
the third perfect one in a row they grow again. The ring in the corner is the number of agents still
running. If one needs you the game waits, and goes on when you press the button.

**The crystal ball.** Think of a yes-or-no question, press twice, and Pip looks into it for you. It has seen
a few projects.

**Parties.** `pipnik party "Shipped!"` sets off fireworks on the display for twelve seconds, or until you
press the button. It can go at the end of any script that takes a while:

```bash
make deploy && pipnik party "Shipped!"
```

There are also some on the first occasion that you are at the Mac in a new year.

**Sounds.** The Mac can purr when an agent finishes and ping when one needs
you: `pipnik set sounds on`.

## The button

The one marked BOOT on the board. In the printed rocket, squeeze the two side fins.
On the Hosyond 3.5-inch S3 you can also tap, double-tap or hold anywhere on the touchscreen.

| Button | What happens |
|---|---|
| Press | On NEEDS INPUT, open the agent's app. Otherwise go through the pages: usage, today, badges, Tower, crystal ball, and back. A page closes by itself after 12 seconds, that of the badges after 30 |
| Press twice | Change the brightness: full, medium, low, off. When it is off, any press brings it back. On the page for today, change Pip's coat; on that of Tower, start the game; on that of the crystal ball, ask it |
| Hold | Turn the picture by a quarter, or by half in the printed rocket. It is remembered |
| In a game | Press to drop the floor, hold to leave |

The other button, RESET, starts the display again. It does no harm.

## The light

The status light is on the Waveshare board.

| Light | What it means |
|---|---|
| Blinking blue | An agent is waiting for you; twice as fast once that has been so for three minutes |
| Every colour in turn | A party |
| Three green blinks | An agent has finished, or a limit you had nearly used up has reset |
| Flickering orange | Agents are running: the rocket's exhaust, brighter the more there are. Red if a limit is at 90 % or more |
| Amber | A limit is at 75 % or more, and the rocket is on its pad |
| Pulsing red | A limit is at 90 % or more, and the rocket is on its pad |
| Off | None of these |

## Settings

`pipnik set` lists them all, with what they are now. `pipnik set NAME VALUE` changes one, at once.

| Setting | What it can be |
|---|---|
| `name` | What Pip is called, up to 11 letters |
| `companion` | `on` or `off`. Pip keeps its level while it is gone |
| `coat` | `cloud`, `ginger`, `midnight`, and with enough badges `mint`, `rose` and `gold` |
| `look` | `rocket` or `plain` |
| `case` | `on` when it is in the printed rocket: the light gets brighter, and holding the button turns the picture by half |
| `sounds` | `on` or `off` |
| `accounts` | `claude`, `openai`, `both`, or `auto`: those that you use on this Mac |

These three are kept by the display itself, so it has to be plugged in:

| Setting | What it can be |
|---|---|
| `rotation` | `0` to `3` |
| `brightness` | `bright`, `medium`, `low`, `off` |
| `best` | The best score in Tower. `0` to start over |

## Commands

```bash
pipnik status                 # the limits, the agents and Pip, in the terminal
pipnik status --json          # the same, for other programs
pipnik set                    # see above
pipnik party "Shipped!"       # see above
pipnik demo tour              # everything that the display can do, in a minute
pipnik demo ask --for 20      # one made-up situation; `pipnik demo --help` lists them
pipnik press                  # as if the button had been pressed; also `double` and `hold`
pipnik shot screen.png        # what is on the screen; `--scale 3` makes it larger
pipnik doctor                 # checks everything
pipnik flash                  # installs the released Waveshare firmware
python3 host/pipnik.py flash --board hosyond  # builds and installs from the repository for the S3
```

If it says `command not found: pipnik`, the folder `~/.local/bin` is not on your `PATH`. This adds it, for
terminals that you open from then on:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
```

## Updating and removing

To update, in the folder that you cloned:

```bash
git pull
./install.sh
```

That updates the firmware too if there is a newer one. Your settings, Pip's level and the badges stay.

`pipnik uninstall` stops Pipnik, deletes it, and puts Claude Code's status line back to what it was. What Pip
has achieved is kept in case you change your mind; with `--everything` that goes too. The board keeps the
firmware until you put something else on it. If you want to be able to go back to what the board came with,
save that before you set up Pipnik, with [esptool](https://docs.espressif.com/projects/esptool/):

```bash
esptool --port /dev/cu.usbmodem1101 read-flash 0 ALL before-pipnik.bin   # to save it
esptool --port /dev/cu.usbmodem1101 write-flash 0 before-pipnik.bin      # to put it back
```

## When something is wrong

`pipnik doctor` knows most of what can go wrong. It says nothing about your projects, so you can paste what
it prints into a [bug report](https://github.com/hospadam/pipnik/issues/new/choose).

**The display says "open Claude Code to sync".** Pipnik has no usage reading from the past five
hours. Check `/usage` in Claude Code or get an answer in a terminal with Pipnik's status line enabled.
Run `pipnik doctor` to see when the limits last updated.

**"No plan limits reported".** Claude Code or Codex works, but with an API key or through a cloud provider,
which have no such limits.

**The picture is on its side, or upside down.** Hold the button for a second.

**There is no picture, but the doctor finds the display.** It may be switched off: press the button.

**Colours are wrong, or red and green are swapped on the light.** You may have another version of the board.
[Tell which one](https://github.com/hospadam/pipnik/issues/new/choose).

**`pipnik flash` does not get through.** Unplug the board, hold its BOOT button while you plug it in again, let
go, and try once more. Use a cable that carries data.

**An agent does not show up, or the button does not find its app.** See below.

The log is `~/Library/Logs/pipnik.log`.

## What it cannot know

- Claude Code reports a finished session and an unused one alike, as idle, so a session gets the check mark
  only after Pipnik has seen it working.
- Stopping Claude partway (Esc) also counts as finished. Interrupting Codex does not.
- Runs count towards the day's totals, Pip's level and the badges only while Pipnik is running. The display
  does not have to be plugged in for that.
- An agent that another one started, such as a Codex subagent or a plugin's code reviewer, is taken as part of
  that one's work and not shown.
- The button brings an agent's app to the front, but cannot pick the right window or tab in it. It cannot find
  the app of an agent inside `tmux` or on another machine. If you have Codex open in two terminal apps, it goes
  by the folder.
- Codex does not tell when it waits for your approval, so Pipnik
  [works it out](how-it-works.md#where-the-numbers-come-from). A command that asks to leave the sandbox shows up
  after 4 or 5 seconds. Anything else, such as deleting files, changing some outside of the project, or typing
  into a program that runs outside of the sandbox, does so once it has taken too long: that is after about 14
  seconds, or 34 if the agent does it in a script. The alert goes away a second or two after you approve; in
  rare cases it takes up to half a minute.
- When Codex wants your approval for a tool of an MCP server, or such a server asks you something, that is only
  noticed if the agent uses it in a script.
- Closing the window of a Codex does not end its turn: that goes on in the background. If it waits for you, it
  stays on the display. `codex resume` in the same folder gets you the question back.
- Codex does not log when you close a conversation, so its check mark goes away after an hour.
- Codex can ask something and carry on without an answer. That stops being flagged after an hour.
- What Pipnik goes by with Codex is not documented, so an update of Codex could break that half until Pipnik
  catches up.
