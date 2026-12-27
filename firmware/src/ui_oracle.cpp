// Draws the companion with its crystal ball.
#include <ctype.h>
#include <math.h>

#include "screens.h"

void drawOracle(Gfx& g, int W, int H, const Model& m) {
  const bool landscape = W > H;
  const Oracle& oracle = m.oracle;
  const bool knows = oracle.knows(m.ms);
  const bool gazes = oracle.asked() && !knows;

  char title[24];
  snprintf(title, sizeof(title), "ASK %s", m.buddy.name);
  for (char* c = title; *c; c++) *c = toupper((unsigned char)*c);
  const int tx = landscape ? (LARGE_PANEL ? 351 : 226) : W / 2;
  text(g, title, landscape ? tx : LARGE_PANEL ? 20 : 10, LARGE_PANEL ? 36 : 22, LARGE_PANEL ? BOLD12 : BOLD, C_TEXT,
       landscape ? textdatum_t::baseline_center : textdatum_t::baseline_left);

  // Stars all around, which hurry while it is thinking.
  const int cx = landscape ? (LARGE_PANEL ? 117 : 78) : W / 2;
  const int floorY = LARGE_PANEL ? (landscape ? 232 : 298) : landscape ? H - 18 : 196;
  const uint32_t turn = gazes ? 2400 : 24000;
  for (int i = 0; i < 9; i++) {
    const float a = (i / 9.0f + (m.ms % turn) / (float)turn) * 6.2832f;
    const float far = LARGE_PANEL ? (landscape ? 109 : 121) : landscape ? 66 : 74;
    const float x = cx + cosf(a) * far, y = floorY - (LARGE_PANEL ? 101 : landscape ? 62 : 72) + sinf(a) * far;
    const float size = 0.9f + 0.9f * fabsf(sinf((m.ms % 6283 + i * 700) / 500.0f));
    stroke(g, x, y, x, y, size, i % 3 ? 0xB79CFF : 0xFFE27A);
  }

  const bool justNow = knows && oracle.age(m.ms) < Oracle::GAZES_MS + 2600;
  BuddyLook look = lookFor(m, justNow ? Mood::Happy : Mood::Calm);
  look.hat = Hat::Wizard;
  look.gazing = gazes;
  look.gazeY = -1;
  if (justNow) look.accent = 0xFFD94F;
  const int size = LARGE_PANEL ? (landscape ? 114 : 138) : landscape ? 72 : 88;
  drawBuddy(g, cx, floorY, size, look);
  drawCrystalBall(g, cx, floorY, size, look);

  const int ty = LARGE_PANEL ? (landscape ? 159 : 384) : landscape ? 92 : 254;
  if (knows) {
    drawBanner(g, oracle.answer(), tx, ty, landscape ? (LARGE_PANEL ? 242 : 176) : W - 10);
  } else if (gazes) {
    static const char* const HUMS[] = {"hmm.", "hmm..", "hmm..."};
    text(g, HUMS[oracle.age(m.ms) / 400 % 3], tx - 24, ty + 4, SMALL, C_BUDDY, textdatum_t::baseline_left);
  } else {
    text(g, "think of a question", tx, ty - 8, SMALL, C_TEXT, textdatum_t::baseline_center);
    text(g, LARGE_PANEL ? "and double-tap" : "and press twice", tx, ty + 14, SMALL, C_SUB, textdatum_t::baseline_center);
  }
}
