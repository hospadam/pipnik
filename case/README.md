# Build the rocket

This case fits the Waveshare C6. For the 3.5-inch Hosyond S3, see [Pipnik Solo](terminal/solo/README.md).

![Three finished rockets in the dark. The cloud under the first is off, under the second it glows orange, under the third blue](guide/trio.jpg)

*Nothing is running, agents are working, one of them needs you.*

A case for Pipnik, 12.5 cm tall: ten printed parts that hook, slide and twist into each other. It
takes no glue, no screws and no tools, and nothing needs supports. The light of the board shines into
the cloud, so you can tell from across the room how things are, and squeezing the two side fins
presses its button.

> [!IMPORTANT]
> **Nobody has printed this version yet.** It is designed from the maker's drawing of the board and
> from photos, and has been put together in the computer, step by step, where everything fits. Your
> board, printer and cable have not been asked. So print the two small tests below before the rest,
> and please [tell how it went](https://github.com/hospadam/pipnik/issues/new/choose), best with
> measurements. All pictures here are computer-made, too.

## What you need

- **The board without pin headers**, [as in the README](../README.md#choose-a-display). The pins that are
  soldered to the -M version are in the way.
- **A printer** with a bed of 180 × 180 mm or more, a 0.4 mm nozzle, and PLA in white, in red and in
  black, or whatever colours you like.
- **A USB-C cable with a slim, straight plug.** The plug disappears in the rocket. The cable can be
  5.5 mm thick, and the body of the plug 24 mm long and as wide as this:

  | If it is this thick | it can be this wide |
  |---|---|
  | 6 mm | 15.5 mm |
  | 7 mm | 15 mm |
  | 8 mm | 15 mm |
  | 9 mm | 13.5 mm |

- **Six coins**, if you want it to stand more firmly. They lie under the cloud in two stacks, each up
  to 22 mm wide and 6 mm high. Six US nickels fit.

All files are in the folder [`print`](print). They open in Bambu Studio, PrusaSlicer, OrcaSlicer or
Cura; for anything else there is an STL of every part in [`print/stl`](print/stl), turned the way it
should be printed. The standard 0.2 mm profile is right. Leave supports off, the size at 100 %, and the
parts lying as they are.

## Fit the screen first

Print **[0-screen.3mf](print/0-screen.3mf)** in black: the frame that holds the board, and three
versions of the spring that keeps it there. That is about 4 g and 20 minutes.

| <img src="guide/frame.jpg" width="420" alt="From the back, the board fits between the tall side tabs with USB at the rounded end of the frame"> | <img src="guide/clip.jpg" width="420" alt="The H-shaped clip points away from USB. Its four pads face the brass posts"> |
|---|---|
| **Seat the board.** Let the parts cool. Set the frame face down on a clean, flat surface. Its two tabs with rectangular holes should point up. Lower the unplugged board straight in, screen down, with USB at the rounded end. The corners should settle between the stops. Keep the ribbon clear of the lower ledges. | **Start with the two-hole clip.** Point the little triangle away from USB. The four raised pads face the four brass posts. Press both ends of the crossbar evenly until they catch in the side windows, and look at both ends to make sure. Keep pressure off the glass and the socket. |

Hold the frame over the table and gently tilt it. The board should stay flat and quiet, with an even
border, and both buttons should move freely. Plug it in briefly and check the whole picture. Stop if the
display discolours, the board bends or a tab turns white.

- The clip with **one hole** reaches 0.6 mm less. Use it if the one with two holes is too tight. Never
  force a latch.
- The one with **three holes** reaches 0.6 mm more. Use it only if both ends latched and the board still
  rocks front to back.

To change clips, unplug the board. Support the crossbar while easing one side tab outward just enough to
lift that end free. If the board shifts sideways, check the corner stops again; a longer clip does not
help against that.

## Try the tracks and locks

Print **[0-test-piece.3mf](print/0-test-piece.3mf)** and **[0-lock-test.3mf](print/0-lock-test.3mf)** in
white: a piece of the slide that the screen goes into, and both twist joints.

<img src="guide/test.jpg" width="480" alt="The black frame with the screen slides down the white trial tracks, USB end first">

1. Slide the frame with the board into the trial tracks from the top, USB end first. Push on the black
   rim. It should sit just below the top without rocking. Lift it straight back out. In the finished
   rocket, the nose keeps it from moving up.
2. Fit the round nose ring over the neck with the open front. Fit the collar with the flat front over the
   smaller tube.
3. Hold each lower piece still and turn its upper ring clockwise by about 32°, seen from above. Feel for a
   catch and stop. Pull gently to check, then turn it back to release it.

If the screen or a joint is loose or gets stuck, stop here. Look for strings in the tracks, and for slots
beside the spring tabs that have fused.

## Print the rest

**[1-white.3mf](print/1-white.3mf):** the body, the cloud, and a tray for the coins if you want it. Take a plain
white; matte kinds usually let less light through.

<img src="guide/part-hull.jpg" width="150" alt="Body"> <img src="guide/part-cloud.jpg" width="150" alt="Cloud"> <img src="guide/part-tray.jpg" width="150" alt="Coin tray">

**[2-red.3mf](print/2-red.3mf):** the nose, the left fin with a long finger, the right fin with one dot on its hook,
and the rear fin with two.

<img src="guide/part-nose.jpg" width="150" alt="Nose"> <img src="guide/part-fin-left.jpg" width="150" alt="Left fin"> <img src="guide/part-fin-right.jpg" width="150" alt="Right fin"> <img src="guide/part-fin-rear.jpg" width="150" alt="Rear fin">

**[3-dark.3mf](print/3-dark.3mf):** the engine bell, and the screen frame and the two-hole clip once more. If yours
from the test are good, print only the bell.

<img src="guide/part-bell.jpg" width="150" alt="Engine bell"> <img src="guide/part-panel.jpg" width="150" alt="Screen frame"> <img src="guide/part-clip.jpg" width="150" alt="Clip">

## Put it together

| <img src="guide/fins.jpg" width="420" alt="A fin moves towards the body from the left and then down"> | <img src="guide/clip.jpg" width="420" alt="The clip locks into the back of the frame"> |
|---|---|
| **1. Hook in the three fins.** The one with the long finger goes on the left, one dot on the right, two dots at the back. Insert both hooks about 2.5 mm high and slide each fin down through the snug last step. The tips must sit just below the rim. The nose locks them in step 6. | **2. Check the screen.** It is in its frame [as above](#fit-the-screen-first), the triangle on the clip points away from the USB socket, and both ends are latched. |
| <img src="guide/cable.jpg" width="420" alt="The cable runs through the cloud, the bell and the body. Its plug sticks out at the top, its other end leaves at the back of the cloud"> | <img src="guide/lower.jpg" width="420" alt="The cable is plugged into the screen above the body"> |
| **3. Thread the cable.** Push the plug up through the cloud from below, through the engine bell with its wide end down, and through the body until it comes out at the top. Then lay the cable into the gap at the back of the cloud. | **4. Plug it in.** Hold the screen above the body and support the board while you plug in the cable. Check the picture, and that the pads of the clip still sit on their posts. |
| <img src="guide/test.jpg" width="420" alt="A cutaway shows how the screen slides down both tracks"> | <img src="guide/nose.jpg" width="420" alt="The nose above the body, with an arrow clockwise"> |
| **5. Slide the screen into the body.** Start both black flanges in the tracks at the same time. Press down on the frame while drawing the cable through gently. The top edge should end up just below the rim. Check that the left fin presses the button. | **6. Twist on the nose.** Line up the grooves with the three lugs and lower the nose all the way. Turn it clockwise by about 32° until the two spring tabs catch, and stop there. Check that the fins cannot be lifted out. |
| <img src="guide/cloud.jpg" width="420" alt="The rocket above the cloud, its screen turned to the right, with an arrow clockwise"> | <img src="guide/coins.jpg" width="420" alt="The finished rocket above the tray, which holds two stacks of coins"> |
| **7. Set the rocket on its cloud.** Put the bell on the tube. Hold the rocket with its screen turned a little to the right and let it drop on, which only works one way round. Hold the cloud still and turn the body clockwise by about 32° until it catches, with the way out for the cable at the back. Draw out the spare cable, and tug gently to check that the cloud stays on. | **8. Add the coins.** Put a stack on each side of the tray and press the rocket down onto it until it clicks. It also stands without. |

Then tell Pipnik that it is in its case:

```bash
pipnik set case on
```

That makes the light four times as bright, because it has to get through the plastic. It also makes
holding the button turn the picture half way round rather than a quarter.

## Squeeze the fins

<img src="guide/button.jpg" width="480" alt="Arrows press on the two side fins">

The left fin presses the button of the board when you squeeze the two side fins. Once is for the next
page, or for the app of an agent that needs you; twice for the brightness; holding turns the picture.

## If something is off

- **The nose or the cloud is hard to turn.** Back off and set it on again. Check the fin tips, the bell and
  the cable. Clear debris from the grooves and from the slots beside the spring tabs, but leave the rounded
  bumps as they are.
- **A fin does not slide down.** Check the dots on the hooks. Press toward the body near the top hook as you
  slide it down, and do not bend the blade.
- **Squeezing does nothing.** Check the four pads, both latches and how high the frame sits. Try the button of
  the bare board before you change the fin.
- **The button seems pressed all the time.** File a little off the tip of that finger.
- **The cloud hardly glows.** How bright it gets depends on the filament. Print the cloud again in natural or
  translucent PLA, which lets more light through.
- **You want to take it apart.** Hold the cloud and turn the body counterclockwise. Hold the body and turn the
  nose counterclockwise. Feed the cable back in and slide the black frame up by its rim. Unplug it before you
  release the clip.

## Change the design

[`rocket.py`](rocket.py) is the design, with all its measurements at the top. It takes Fusion on a Mac to build
it, open and with its MCP server switched on:

```bash
python3 case/build.py     # has Fusion build the parts
uv run case/make.py       # tries every step of the assembly, then writes the files in case/print
/Applications/Blender.app/Contents/MacOS/Blender --factory-startup -b -P case/pictures.py
```

The last one draws the pictures on this page. To work on it by hand instead, open
[`rocket.step`](rocket.step) in any CAD program.

If you want to show what you have made of it, please send a STEP file, not one of Fusion's own (`.f3d`). Fusion
fills those up with leftovers of its memory, and there have been pieces of a sign-in among them.
