// The planets on the rocket's way. They are worked out pixel by pixel, which takes longer than
// a whole frame may, so draw them once and keep the result.
#pragma once

#include "draw.h"

enum class Planet : uint8_t { Earth, Moon, Mars, Jupiter, Saturn };

// Draws one with its middle at `cx`, `cy` and `r` pixels from there to its edge. Saturn's ring
// goes out to a little over twice that.
void drawPlanet(Gfx& g, int cx, int cy, int r, Planet kind);
