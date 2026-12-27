// Fireworks, for whatever the Mac says there is to celebrate.
#include <math.h>
#include <string.h>

#include "screens.h"

// Rockets go up one after another, burst, and the sparks burn out as they fall.
static void drawFireworks(Gfx& g, int W, int H, uint32_t ms) {
  static const int ROCKETS = 5, SPARKS = 16;
  static const uint32_t RISE = 500, BURN = 1400, LIFE = RISE + BURN;
  float ways[SPARKS][2];
  for (int i = 0; i < SPARKS; i++) {
    ways[i][0] = cosf(i * 6.2832f / SPARKS);
    ways[i][1] = sinf(i * 6.2832f / SPARKS);
  }
  for (int i = 0; i < ROCKETS; i++) {
    const uint32_t t = ms + i * LIFE / ROCKETS;
    const uint32_t age = t % LIFE;
    const uint32_t r = scramble(t / LIFE * ROCKETS + i);
    const float x = W * (0.15f + r % 71 * 0.01f);
    const float y = H * (0.10f + (r >> 8) % 27 * 0.01f);
    if (age < RISE) {
      const float left = 1 - age / (float)RISE;
      const float at = y + (H - y) * left * left;
      stroke(g, x, at, x, at + 2 + 12 * left, 1, 0xFFE9B0);
      continue;
    }
    const float burnt = (age - RISE) / (float)BURN;
    const float slow = (1 - burnt) * (1 - burnt);
    const float reach = (1 - slow * slow) * (38 + (r >> 20) % 20);
    const float fallen = burnt * burnt * 26;
    for (int s = 0; s < SPARKS; s++) {
      // Every other one stays closer in and has another colour.
      const float far = reach * (s % 2 ? 0.55f : 1);
      const uint32_t color = PARTY_COLORS[((r >> 16) + s % 2 * 2) % 6];
      const float tail = far * (0.65f + 0.3f * burnt);
      stroke(g, x + ways[s][0] * tail, y + ways[s][1] * tail + fallen * 0.8f, x + ways[s][0] * far,
             y + ways[s][1] * far + fallen, 1.9f - burnt * 0.9f, mix(color, C_BG, burnt * burnt));
    }
  }
}

void drawBanner(Gfx& g, const char* s, int cx, int cy, int maxW) {
  static const lgfx::IFont* const FONTS[] = {BOLD18, BOLD12, BOLD};
  char first[32];
  strlcpy(first, s, sizeof(first));
  // The space nearest to the middle, if there is one.
  const int n = strlen(first);
  int cut = -1;
  for (int i = 0; i < n; i++) {
    if (first[i] == ' ' && (cut < 0 || abs(2 * i - n) < abs(2 * cut - n))) cut = i;
  }
  if (cut < 0 || widthOf(g, s, BOLD18) <= maxW) {
    for (const lgfx::IFont* font : FONTS) {
      if (widthOf(g, s, font) <= maxW || font == BOLD) {
        return fitText(g, s, cx, cy + 12, maxW, font, C_TEXT, textdatum_t::baseline_center);
      }
    }
  }
  first[cut] = '\0';
  const char* second = first + cut + 1;
  for (const lgfx::IFont* font : FONTS) {
    if (font != BOLD && (widthOf(g, first, font) > maxW || widthOf(g, second, font) > maxW)) continue;
    const int pitch = font == BOLD18 ? 34 : font == BOLD12 ? 26 : 22;
    fitText(g, first, cx, cy + 10 - pitch / 2, maxW, font, C_TEXT, textdatum_t::baseline_center);
    return fitText(g, second, cx, cy + 10 + pitch / 2, maxW, font, C_TEXT, textdatum_t::baseline_center);
  }
}

void drawParty(Gfx& g, int W, int H, const Model& m) {
  const bool landscape = W > H;
  const bool buddy = m.buddy.shown;
  drawFireworks(g, W, H, m.ms);
  if (buddy) {
    BuddyLook look = lookFor(m, Mood::Happy);
    look.hat = Hat::Party;
    drawBuddy(g, landscape ? (LARGE_PANEL ? 100 : 60) : W / 2, H - 10, LARGE_PANEL ? 132 : landscape ? 80 : 72, look);
  }
  if (landscape) {
    drawBanner(g, m.party, buddy ? (LARGE_PANEL ? 337 : 214) : W / 2, LARGE_PANEL ? 172 : 88, buddy ? (LARGE_PANEL ? 260 : 196) : W - 16);
  } else {
    drawBanner(g, m.party, W / 2, buddy ? (LARGE_PANEL ? 196 : 150) : H / 2, W - 10);
  }
}
