# Pipnik Solo · three printed pieces

![Solo, rendered from the print files](solo.png)

For the [Hosyond ES3C35P](https://www.lcdwiki.com/res/ES3C35P/3.5inch_ESP32-S3_touch_Size.pdf). Bring the display and a USB-C data cable.
The two shell halves slide into one fixed 14° dock. No glue, clips, screws, nuts, tape or feet.
The cat and lettering are recessed details. The glass handles input.

**Prototype, not yet physically tested.** The dock is the retainer. Support both halves when the
display is out of the dock. Carry the assembled unit by the base. Keep it upright.

## Bambu Studio

Download [Pipnik-Solo-P1S.3mf](Pipnik-Solo-P1S.3mf?raw=true) and open it as a project. Confirm P1S, 0.4 mm nozzle,
textured PEI, Generic PLA, 0.20 mm layers, three walls, 20% gyroid and supports off.
Only the dock has floating vertical shell detection disabled to avoid
a Bambu Studio toolpath error. Check the 12 mm channel bridge in Preview.
Choose the actual spool for each plate. One spool works for everything.

1. **Fit checks** — about 30 minutes and 9 g. Rest the unpowered board face down on the small
   frame, USB toward the larger window margin. Check alignment at all four pins. The board
   should sit flat on the shoulders without pressing the glass. Try the little socket over a pin
   with the board removed. Save the U-shaped rail sample for step 2.
2. **Shell** — about 2 h 20 min and 73 g. Check for first-layer flare or rough edges.
   Close the empty halves. Slide the rail sample down a straight side in the direction of the
   channel, with its lips over the front and back. It should glide without squeezing.
   Stop if it binds. The channel is 32.6 mm across for a 32 mm body.
3. **Dock** — about 4 h 2 min and 112 g. Print upright as laid out. Dry-fit the empty shell
   before installing the electronics. The dock footprint is 102 × 108 mm.

## Other printers

Use the [individual STLs](print/) at 100% scale in millimetres. Keep the supplied orientations.
Start with the three files named `test-*`. For the finished case print one each of
`01-front`, `02-back` and `03-dock`. The same fit checks apply.

## Assembly

1. With the cable disconnected from the computer, feed the USB-C tip **up from underneath**
   the dock through the large opening. Pull through enough slack to work comfortably.
2. Rest the front shell face down on a clean, soft surface. Lower the board onto the pins,
   USB toward the cat. Connect the cable and seat it in the bottom notch. Never push on the glass.
3. Align the four hollow posts with the pins and close the shell. Hold both halves together
   as you lower them along the inclined rails. Pull the slack gently out below the dock.
4. Tilt the dock while supporting the shell. Lay the cable into the [underside groove](underside.png)
   so it exits at the [rear of the base](rear.png). Check that it sits above the desk surface,
   the plug is relaxed and both corners of the shell rest evenly on the ledges.
5. Connect to your Mac and check touch. To remove, disconnect from the Mac, free the cable from
   the groove and lift both halves together, feeding slack back up through the dock.

The modeled straight USB-C plug body is 18 × 11.8 × 32 mm with 14 mm of strain relief.
The channel is 12 mm wide and 9 mm deep. The clearance check uses a flexible 6 mm lead
bending around a 17.6 mm centerline radius. Use a slimmer flexible cable if yours resists the turn.
The two small holes in the back give access to BOOT and RESET.

The model checks nominal board, plug and shell clearance and samples the insertion path.
Bambu Studio sliced all three plates without warnings. Printed fit, cable flexibility and
resistance to sliding or tipping still need hands-on checks.

From this directory, run `uv run build.py` to regenerate the STLs. The Bambu project is a separate saved layout.
