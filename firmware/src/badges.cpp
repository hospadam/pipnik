#include "badges.h"

#include <math.h>

const BadgeInfo BADGE_INFO[BADGES] = {
    {"First run", {"an agent finished", ""}, 0x2FA85F},
    {"Full house", {"five agents", "at once"}, 0x3F7FE8},
    {"Duet", {"two agents", "at once"}, 0x7C56D8},
    {"Marathon", {"a run of more", "than an hour"}, 0xE07B2C},
    {"Night owl", {"a run finished", "after midnight"}, 0x2B3778},
    {"Early bird", {"a run finished", "before 8 am"}, 0x3E9FD8},
    {"Quick draw", {"answered within", "10 seconds"}, 0x4A3FB8},
    {"Busy bee", {"25 runs", "in one day"}, 0x6FA83A},
    {"On a roll", {"runs on five days", "in a row"}, 0x7A2A3C},
    {"Century", {"100 runs", ""}, 0xC08A12},
    {"Skyscraper", {"20 floors", "in Tower"}, 0xD14A86},
    {"Bullseye", {"5 perfect floors", "in a row"}, 0x26918B},
};

namespace {

constexpr uint32_t WHITE = 0xFFFFFF;
constexpr uint32_t SUN = 0xFFD54A;
constexpr uint32_t OFF_FACE = 0x1D1D22;
constexpr uint32_t OFF_INK = 0x55555E;

// Draws in units of a tenth of the medal's radius, from its middle, x to the right and y
// down. A badge that has not been earned has only two colours.
struct Medal {
  Gfx& g;
  float cx, cy, k;
  uint32_t face;
  bool earned;

  uint32_t ink(uint32_t c) const { return earned ? c : OFF_INK; }
  float px(float x) const { return cx + x * k; }
  float py(float y) const { return cy + y * k; }

  void line(float x0, float y0, float x1, float y1, float r, uint32_t c) const {
    stroke(g, px(x0), py(y0), px(x1), py(y1), r * k, c);
  }
  void dot(float x, float y, float r, uint32_t c) const { line(x, y, x, y, r, c); }
  void box(float x0, float y0, float x1, float y1, float r, uint32_t c) const {
    roundBox(g, px(x0), py(y0), px(x1), py(y1), r * k, c);
  }
  void tri(float x0, float y0, float x1, float y1, float x2, float y2, uint32_t c) const {
    triangle(g, px(x0), py(y0), px(x1), py(y1), px(x2), py(y2), c);
  }
  void ring(float x, float y, float r, float thick, uint32_t c) const {
    arc(g, px(x), py(y), r * k, thick * k, 0, 360, c);
  }
};

void drawPicture(const Medal& b, int number) {
  const uint32_t white = b.ink(WHITE);
  const uint32_t sun = b.ink(SUN);
  switch (number) {
    case 0:  // a check, as finished agents have
      b.line(-4.2f, 0.4f, -1.2f, 3.6f, 1.3f, white);
      b.line(-1.2f, 3.6f, 4.6f, -3.2f, 1.3f, white);
      break;
    case 1:  // a house
      b.tri(-6.6f, -0.4f, 6.6f, -0.4f, 0, -6.4f, white);
      b.box(-4.4f, -1, 4.4f, 5.2f, 0.4f, white);
      b.box(-1.3f, 1.4f, 1.3f, 5.2f, 0.3f, b.face);
      break;
    case 2:  // two rings, linked
      b.ring(-2.4f, 0, 3.4f, 1.5f, white);
      b.ring(2.4f, 0, 3.4f, 1.5f, sun);
      break;
    case 3:  // a stopwatch
      b.box(-1.2f, -7, 1.2f, -4, 0.5f, white);
      b.line(4, -3.6f, 4.8f, -4.4f, 0.8f, white);
      b.dot(0, 1, 5.2f, white);
      b.dot(0, 1, 3.8f, b.face);
      b.line(0, 1, 1.8f, -1.2f, 0.7f, white);
      break;
    case 4:  // a crescent moon and stars
      b.dot(-0.8f, 0.4f, 5.4f, sun);
      b.dot(1.8f, -1.4f, 4.7f, b.face);
      b.dot(3.2f, -3.6f, 0.8f, white);
      b.dot(5, 0.4f, 0.6f, white);
      break;
    case 5:  // the sun comes up
      for (int i = 0; i < 5; i++) {
        const float a = 3.1416f * (0.1f + 0.2f * i);
        b.line(-cosf(a) * 5.2f, 2.6f - sinf(a) * 5.2f, -cosf(a) * 6.8f, 2.6f - sinf(a) * 6.8f, 0.6f, sun);
      }
      b.dot(0, 2.6f, 3.6f, sun);
      b.box(-7, 2.6f, 7, 7, 0, b.face);
      b.line(-6, 3.4f, 6, 3.4f, 0.7f, white);
      b.line(-3.4f, 5.6f, 3.4f, 5.6f, 0.6f, white);
      break;
    case 6:  // lightning
      b.tri(2, -7, -4.4f, 1.1f, 0.9f, 1.1f, sun);
      b.tri(-2, 7, 4.4f, -1.1f, -0.9f, -1.1f, sun);
      break;
    case 7: {  // a bee
      const uint32_t dark = b.earned ? 0x2A2418 : b.face;
      b.dot(-0.6f, -3.6f, 2.3f, b.earned ? 0xDFF1FF : 0x3E3E46);
      b.dot(2.6f, -3.4f, 2, b.earned ? 0xDFF1FF : 0x3E3E46);
      b.tri(5, 0.2f, 5, 2.6f, 7.4f, 1.4f, dark);
      b.line(-2.4f, 1.4f, 2.6f, 1.4f, 3.2f, sun);
      b.line(-0.2f, -1, -0.2f, 3.8f, 0.8f, dark);
      b.line(2.9f, -0.8f, 2.9f, 3.6f, 0.8f, dark);
      b.dot(-3.8f, 0.6f, 0.6f, dark);
      break;
    }
    case 8: {  // a flame
      const uint32_t outer = b.ink(0xFF8A2B);
      b.dot(0, 2.2f, 4.2f, outer);
      b.tri(-4, 1, 3.6f, 0.2f, 1, -7, outer);
      b.tri(-4.2f, 2, -1, 0, -3.6f, -3.2f, outer);
      b.dot(0.2f, 3.4f, 2.3f, b.earned ? SUN : b.face);
      b.tri(-1.9f, 2.6f, 2.3f, 2.6f, 0.8f, -1.2f, b.earned ? SUN : b.face);
      break;
    }
    case 9: {  // its number
      const lgfx::IFont* font = b.k < 3.5f ? &fonts::FreeSansBold9pt7b : &fonts::FreeSansBold18pt7b;
      text(b.g, "100", (int)b.cx, (int)b.cy + (b.k < 3.5f ? 6 : 12), font, white, textdatum_t::baseline_center);
      break;
    }
    case 10:  // a building
      for (int i = 0; i < 3; i++) {
        const float half = 2.6f + i, y = -5.8f + i * 3.8f;
        b.box(-half, y, half, y + 3.3f, 0.4f, white);
        for (int w = -1; w <= 1; w += 2) b.box(w * 1.3f - 0.6f, y + 1, w * 1.3f + 0.6f, y + 2.4f, 0, b.face);
      }
      break;
    case 11:  // a target
      b.dot(0, 0, 6.2f, white);
      b.dot(0, 0, 4.4f, b.earned ? 0xE0393E : b.face);
      b.dot(0, 0, 2.6f, white);
      b.dot(0, 0, 1, b.earned ? 0xE0393E : b.face);
      break;
  }
}

}  // namespace

void drawBadge(Gfx& g, float cx, float cy, float r, int number, bool earned) {
  if (number < 0 || number >= BADGES) return;
  const uint32_t face = earned ? BADGE_INFO[number].color : OFF_FACE;
  const Medal b{g, cx, cy, r / 10, face, earned};
  b.dot(0, 0, 10, earned ? mix(face, WHITE, 0.45f) : 0x34343A);
  b.dot(0, 0, 8.8f, face);
  drawPicture(b, number);
}
