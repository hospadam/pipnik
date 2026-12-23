// Colours and small drawing helpers shared by the screens and the companion.
#pragma once

#define LGFX_USE_V1
#include <LovyanGFX.hpp>

using Gfx = lgfx::LGFX_Sprite;  // the frame being drawn, 16 bits per pixel
using lgfx::textdatum_t;

constexpr uint32_t C_BG = 0x000000;
constexpr uint32_t C_TEXT = 0xFFFFFF;
constexpr uint32_t C_SUB = 0x9A9AA0;
constexpr uint32_t C_DIM = 0x5C5C62;
constexpr uint32_t C_TRACK = 0x2A2A2E;
constexpr uint32_t C_DIVIDER = 0x2A2A2E;
constexpr uint32_t C_AMBER = 0xFFB300;
constexpr uint32_t C_RED = 0xFF453A;
constexpr uint32_t C_ASK = 0x2F7BFF;  // alert background: blue, unlike any usage colour
constexpr uint32_t C_BUDDY = 0xB79CFF;  // the companion's own colour

// LovyanGFX reads a plain int colour as RGB565 and a uint32_t as RGB888. Converting
// every colour here to a typed RGB565 value keeps that from ever being ambiguous.
static inline uint16_t rgb(uint32_t c) {
  return lgfx::color565((c >> 16) & 0xFF, (c >> 8) & 0xFF, c & 0xFF);
}

// Shapes with smooth edges, which can sit between pixels so that slow movement looks smooth.
// LovyanGFX has some of these, but works them out in floating point, which this chip has to
// emulate: it takes 18 ms for one thick line.
void stroke(Gfx& g, float x0, float y0, float x1, float y1, float radius, uint32_t color);
void roundBox(Gfx& g, float left, float top, float right, float bottom, float radius,
              uint32_t color);
// The same at whole pixels, which is many times quicker. Its corners are one pixel each, and
// that is covered by so many sixteenths.
void box(Gfx& g, int left, int top, int right, int bottom, int corner, uint32_t color);
void triangle(Gfx& g, float x0, float y0, float x1, float y1, float x2, float y2, uint32_t color);
// Fills the whole frame with `count` colours that run into each other from top to bottom,
// dithered, since 16 bits per pixel cannot show enough shades to hide the steps. With `rows`, it
// fills only that many from the top.
void gradient(Gfx& g, const uint32_t* colors, int count, int rows = 0);
// Adds light around a point, fading out towards `radius`. Too slow to do in every frame.
void glow(Gfx& g, int cx, int cy, int radius, uint32_t color, float strength);
// Part of a ring, with round ends. Angles are in degrees, clockwise from three o'clock.
void arc(Gfx& g, float cx, float cy, float radius, float thick, float from, float to,
         uint32_t color);

// Like drawString and textWidth of the library, which takes a fifth of a millisecond for one
// large letter.
void text(Gfx& g, const char* s, int x, int y, const lgfx::IFont* font, uint32_t color,
          textdatum_t datum);
int widthOf(Gfx& g, const char* s, const lgfx::IFont* font);

// `a` turning into `b` as `t` goes from 0 to 1.
static inline uint32_t mix(uint32_t a, uint32_t b, float t) {
  uint32_t out = 0;
  for (int shift = 0; shift <= 16; shift += 8) {
    const int from = (a >> shift) & 0xFF;
    const int to = (b >> shift) & 0xFF;
    out |= (uint32_t)(from + (int)((to - from) * t)) << shift;
  }
  return out;
}

// A number that looks random but is always the same for the same `n`, so that animation
// needs no memory and a preview shows exactly what the board would.
static inline uint32_t scramble(uint32_t n) {
  n = (n ^ (n >> 15)) * 2654435761u;
  n = (n ^ (n >> 13)) * 3266489917u;
  return n ^ (n >> 16);
}
