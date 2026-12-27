# What the display and the computer say to each other

One line of JSON at a time, over the serial port that the board's USB socket provides. Nothing about it is
particular to a Mac, to Claude or to Codex. If you want the display to show other agents, or to work with
another system, this is all it needs.

To try it, [stop the feeder](how-it-works.md#the-cable), and in the folder of the repository run this with
Python:

```python
import sys, time
sys.path.insert(0, "host")
import device

now = int(time.time())
display = device.connect_once()
display.send({"t": now, "p": [{"n": "Gemini", "c": "4285F4", "ts": now,
                               "w": [{"l": "DAY", "u": 42, "r": now + 7200, "d": 1440}]}]})
print(display.hello())
```

The other way round, `pipnik run -v` prints every line that goes back and forth. If you open the port with
something else: a change of DTR or RTS can restart the board.

## Updates

An update has the whole picture; whatever is left out, is not there. Send one when something changes, and at
least every 45 seconds, or the display takes the link for lost. It may be 2047 bytes long. Text is plain
ASCII. Times are Unix times in seconds.

| Key | What it is |
|---|---|
| `t` | The time now. The one thing that has to be there |
| `z` | Seconds ahead of UTC |
| `c` | 12 or 24-hour clock |
| `k` | 1 for the inside of a rocket, 0 for plain screens; plus 2 in the printed case, where the light has to be brighter |
| `w` | 1 while nobody is at the computer, 2 once that has been so for hours |
| `p` | One or two accounts, see below |
| `g` | Up to five lines for the running screen, see below |
| `gm` | How many agents are left out of those |
| `q` | The agent that needs input, if one does, see below |
| `e` | Runs ever finished. When it goes up, that is celebrated |
| `b` | Pip; without it there is no companion. `n` name, `l` level, `x` percent of the way to the next, `h` hat, `u` a hat that came with this level, `c` coat |
| `a` | Badges: `m` those that were earned, one bit each, `n` the number of one that is news, `k` a coat that comes with it |
| `y` | Today: `f` runs finished, `w` minutes worked, `a` minutes that agents were kept waiting, `m` minutes of the longest run, `d` runs finished on each of the last seven days, `s` days in a row with any |

An account in `p`:

| Key | What it is |
|---|---|
| `n` | Its name, up to 11 characters |
| `c` | Its colour, such as `"D97757"` |
| `pl` | The plan, or `""` |
| `ts` | When its numbers were fetched. After 10 minutes, the display says how old they are |
| `st` | What to show if there are no numbers, such as `"sign in to\nCodex CLI"` |
| `a`, `f` | Agents that are running, and that have finished and are ready for another prompt |
| `w` | Up to two limits: `l` label, `u` percent used, `r` when it resets, `d` how long it lasts in minutes, `o` when it will run out, if that is sooner |

A line in `g`: `p` which account (0 or 1), `j` the project, `n` how many agents, `f` 1 if they have finished,
`s` when the first of them started.

The agent in `q`: `p` which account, `j` the project, `y` why, such as `"needs approval"`, `s` since when, `m`
how many others are waiting too, `o` the app that a press of the button opens.

The numbers for hats, coats and badges are in `firmware/src/buddy.h`, `firmware/src/buddy.cpp` and
`firmware/src/badges.cpp`.

## Commands

| Command | What happens |
|---|---|
| `{"cmd":"hello","id":7}` | Answers with how things are: `dev` (always `"pipnik"`), `fw`, the `id`, `screen`, `rot`, `bl`, `best` and more. Lines are handled in order, so this also tells that everything before it has arrived |
| `{"cmd":"toast","v":"opening Terminal"}` | A few words, for a moment |
| `{"cmd":"greet","n":3}` | Somebody is back, and three runs were finished in the meantime |
| `{"cmd":"party","v":"Shipped!"}` | Fireworks |
| `{"cmd":"press","v":"tap"}` | As if the button had been used: `tap`, `double` or `hold` |
| `{"cmd":"rot","v":0}` | Which way up: 0 to 3 |
| `{"cmd":"bl","v":0}` | Brightness: 0 full, 1 medium, 2 low, 3 off |
| `{"cmd":"best","v":0}` | The best score in Tower |
| `{"cmd":"fresh"}` | What comes next is from somewhere else, so no change in it is news |
| `{"cmd":"shot"}` | The screen from panel memory on the C6 or the submitted framebuffer on the S3: `SHOT <width> <height>`, a line of RGB565 in hex for each row, `END` |

The optional `board` field in a hardware hello identifies the firmware target, `c6-lcd-147`
or `s3-lcd-320x480`. Older Waveshare firmware omits it. The S3 also reports `touch` (whether
the touch controller initialized) and `contacts` (touches since boot).

## Events

What the display says without being asked:

| Event | What it means |
|---|---|
| `{"ev":"open"}` | The button was pressed on NEEDS INPUT. Answer with a `toast` |
| `{"ev":"coat"}` | Another coat, please. Answer with a `toast`, and an update that has it |
| `{"ev":"badge","n":3}` | This badge has been shown. Take it out of `a.n`; it is repeated until you do |
| `{"ev":"tower","n":15,"row":3}` | A game is over: this many floors, and this many perfect ones in a row |
