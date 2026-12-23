// The meter's screens. uiDraw shows whichever one screenFor() picks for the model.
#pragma once

#ifdef PIPNIK_SIM
#include "sim_arduino.h"  // without the board, see firmware/sim and web
#else
#include <Arduino.h>
#endif

#include "model.h"

void uiInit(uint8_t rotation);  // leaves the backlight off
void uiSetRotation(uint8_t rotation);
void uiSetBrightness(uint8_t level);
void uiDraw(const Model& m);
int uiWidth();
int uiHeight();

// Writes the last drawn frame as text: "SHOT <w> <h>", then one line of RGB565 hex
// per row, then "END". Lets the Mac save a screenshot without a camera.
void uiDumpScreenshot(Stream& out);

#ifdef PIPNIK_SIM
// What is on the panel, as RGB565 with the high byte first, and how bright it is.
const uint16_t* uiPixels();
uint8_t uiBrightness();
#endif
