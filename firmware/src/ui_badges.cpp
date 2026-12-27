// Draws the page with all badges, and the moment when a new one has been earned.
#include "badges.h"

#include <math.h>
#include <stdio.h>

#include "screens.h"

static void drawHow(Gfx& g, const BadgeInfo& info, int cx, int y, const lgfx::IFont* font, int pitch) {
  for (const char* line : info.how) {
    text(g, line, cx, y, font, C_SUB, textdatum_t::baseline_center);
    y += pitch;
  }
}

// The same, and how far along it is with those that take a number of something.
static void drawProgress(Gfx& g, const Model& m, int number, int cx, int y, const lgfx::IFont* font, int pitch) {
  static const struct { int number; const char* how; } COUNTED[] = {
      {7, "25 runs in a day"}, {8, "5 days in a row"}, {9, "100 runs"}, {10, "20 floors in Tower"}};
  const unsigned soFar[] = {m.today.finished, m.today.streak, (unsigned)m.finished, m.tower.best()};
  for (int i = 0; i < 4; i++) {
    if (COUNTED[i].number != number) continue;
    char line[24];
    snprintf(line, sizeof(line), i == 3 ? "best: %u" : i == 0 ? "today: %u" : "so far: %u", soFar[i]);
    text(g, COUNTED[i].how, cx, y, font, C_SUB, textdatum_t::baseline_center);
    text(g, line, cx, y + pitch, font, C_BUDDY, textdatum_t::baseline_center);
    return;
  }
  drawHow(g, BADGE_INFO[number], cx, y, font, pitch);
}

void drawBadges(Gfx& g, int W, int H, const Model& m) {
  const bool landscape = W > H;
  int count = 0;
  for (int i = 0; i < BADGES; i++) count += m.badges.earned >> i & 1;
  char line[16];
  snprintf(line, sizeof(line), "%d of %d", count, BADGES);
  const int pad = LARGE_PANEL ? 20 : 10;
  text(g, "BADGES", pad, pad + 12, LARGE_PANEL ? BOLD12 : BOLD, C_TEXT, textdatum_t::baseline_left);
  text(g, line, landscape && !LARGE_PANEL ? 188 : W - pad, pad + 12, SMALL, C_SUB, textdatum_t::baseline_right);

  // Each has its turn to be named and explained.
  const uint32_t open = pageLasts(Page::Badges) - (m.pageUntil - m.ms);
  const int turn = open / BADGE_TURN_MS % BADGES;
  const int columns = landscape ? 4 : 3;
  const float r = LARGE_PANEL ? 30 : landscape ? 18 : 20;
  for (int i = 0; i < BADGES; i++) {
    const float x = LARGE_PANEL ? (landscape ? 48 + i % columns * 73 : 160 + (i % columns - 1) * 90) : landscape ? 30 + i % columns * 46 : W / 2 + (i % columns - 1) * 52;
    const float y = LARGE_PANEL ? 91 + i / columns * 76 : landscape ? 52 + i / columns * 45 : 57 + i / columns * 49;
    if (i == turn) stroke(g, x, y, x, y, r + 3, C_TEXT);
    drawBadge(g, x, y, r, i, m.badges.earned >> i & 1);
  }
  const BadgeInfo& info = BADGE_INFO[turn];
  const bool earned = m.badges.earned >> turn & 1;
  if (LARGE_PANEL) {
    const int cx = landscape ? 390 : W / 2, y = landscape ? 207 : 391;
    if (landscape) drawBadge(g, cx, 117, 52, turn, earned);
    else g.drawFastHLine(24, 361, W - 48, rgb(0x364670));
    text(g, info.name, cx, y, landscape ? BOLD : BOLD12, earned ? C_TEXT : C_SUB, textdatum_t::baseline_center);
    const auto font = landscape ? TINY : SMALL;
    earned ? drawHow(g, info, cx, y + 27, font, 22) : drawProgress(g, m, turn, cx, y + 27, font, 22);
  } else if (landscape) {
    drawBadge(g, 257, 62, 34, turn, earned);
    text(g, info.name, 257, 122, BOLD, earned ? C_TEXT : C_SUB, textdatum_t::baseline_center);
    earned ? drawHow(g, info, 257, 140, TINY, 16) : drawProgress(g, m, turn, 257, 140, TINY, 16);
  } else {
    text(g, info.name, W / 2, 258, BOLD12, earned ? C_TEXT : C_SUB, textdatum_t::baseline_center);
    earned ? drawHow(g, info, W / 2, 281, SMALL, 20) : drawProgress(g, m, turn, W / 2, 281, SMALL, 20);
  }
}

void drawNewBadge(Gfx& g, int W, int H, const Model& m) {
  if (m.badges.news < 0 || m.badges.news >= BADGES) return;
  const bool landscape = W > H;
  const BadgeInfo& info = BADGE_INFO[m.badges.news];
  drawConfetti(g, W, 0, H, m.ms);

  // It pops up, a little too far at first, in front of slowly turning rays.
  const uint32_t age = BADGE_MS - (m.badgeUntil - m.ms);
  const float t = age < 420 ? age / 420.0f : 1;
  const float full = LARGE_PANEL ? 77 : landscape ? 46 : 44;
  const float r = full * (t + 0.35f * sinf(t * 3.1416f));
  const float cx = landscape ? (LARGE_PANEL ? 116 : 78) : W / 2;
  const float cy = landscape ? H / 2 : LARGE_PANEL ? 121 : 74;
  for (int i = 0; i < 12; i++) {
    const float a = (i / 12.0f + m.ms % 12000 / 12000.0f) * 6.2832f;
    const float from = r + 7, to = r + (i % 2 ? 13 : 18);
    stroke(g, cx + cosf(a) * from, cy + sinf(a) * from, cx + cosf(a) * to, cy + sinf(a) * to, 1.6f,
           mix(info.color, C_TEXT, 0.3f));
  }
  drawBadge(g, cx, cy, r, m.badges.news, true);

  const int tx = landscape ? (LARGE_PANEL ? 345 : 232) : W / 2;
  int y = LARGE_PANEL ? (landscape ? 112 : 251) : landscape ? 48 : 158;
  text(g, "NEW BADGE", tx, y, BOLD, mix(info.color, C_TEXT, 0.5f), textdatum_t::baseline_center);
  text(g, info.name, tx, y += 27, BOLD12, C_TEXT, textdatum_t::baseline_center);
  drawHow(g, info, tx, y += 23, SMALL, 20);
  BuddyLook look = lookFor(m, Mood::Happy);
  if (m.badges.coat >= 0) {
    look.coat = m.badges.coat;  // it cannot wait to put that on
    char line[32];
    snprintf(line, sizeof(line), "+ a %s coat", coatName(look.coat));
    text(g, line, tx, y + 42, BOLD, C_BUDDY, textdatum_t::baseline_center);
  }
  if (!landscape) drawBuddy(g, W / 2, H - 4, LARGE_PANEL ? 78 : 36, look);
}
