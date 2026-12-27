// On board: the screen as a hole in the side of a rocket, to go with the case in case/. While
// agents run it is on its way to some planet, with a deck for every project; otherwise it stands
// on its pad. The fuel in its tanks is what is left of each account's plan, or of each limit when
// there is only one account.
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "planets.h"
#include "screens.h"

namespace {

int larger(int a, int b) { return a > b ? a : b; }
int smaller(int a, int b) { return a < b ? a : b; }

// ---------------------------------------------------------------------------
// What stands still
// ---------------------------------------------------------------------------

// Most of the picture stands still, and takes much longer to draw than a frame may. So that
// part is drawn once and kept until something in it changes.
#if defined(PIPNIK_S3) && !defined(PIPNIK_SIM)
uint16_t* kept = nullptr;
#else
alignas(4) uint16_t kept[PIXELS];
#endif
uint32_t keptSum = 0;

// Sums up everything that the still part depends on.
struct Sum {
  uint32_t value = 1;
  Sum& operator<<(uint32_t v) {
    value = scramble(value * 31 + v) | 1;
    return *this;
  }
};

template <typename Draw>
void still(Gfx& g, const Sum& sum, Draw draw) {
#if defined(PIPNIK_S3) && !defined(PIPNIK_SIM)
  if (!kept) kept = (uint16_t*)ps_malloc(PIXELS * sizeof(uint16_t));
  if (!kept) abort();
#endif
  if (sum.value == keptSum) {
    memcpy(g.getBuffer(), kept, PIXELS * sizeof(uint16_t));
    return;
  }
  draw();
  memcpy(kept, g.getBuffer(), PIXELS * sizeof(uint16_t));
  keptSum = sum.value;
}

uint16_t* rowOf(Gfx& g, int y) { return (uint16_t*)g.getBuffer() + y * g.width(); }

// Rows of one colour each, running from `above` to `below`.
void shade(Gfx& g, int top, int bottom, uint32_t above, uint32_t below) {
  for (int y = top; y < bottom; y++) {
    g.fillRect(0, y, g.width(), 1, rgb(mix(above, below, (y - top) / (float)(bottom - top))));
  }
}

// ---------------------------------------------------------------------------
// The cockpit's window
// ---------------------------------------------------------------------------

// It has a dome for a top. Row `y` is open for half[y] pixels on both sides of the middle.
uint8_t half[PANEL_LONG];
int sill = 0;  // where it ends, and the instruments begin

void shapeWindow(int W, int newSill) {
  static const int INSET = 5;
  if (sill == newSill) return;
  sill = newSill;
  const int wide = W / 2 - INSET, dome = smaller(64, sill * 6 / 10);
  for (int y = 0; y < sill; y++) {
    const float u = y - INSET < dome ? 1 - (y - INSET + 0.5f) / dome : 0;
    half[y] = y < INSET ? 0 : (uint8_t)(wide * sqrtf(1 - u * u));
  }
}

bool inWindow(int W, int x, int y) { return y >= 0 && y < sill && abs(x - W / 2) < half[y]; }

// The wall around it, over whatever is outside.
void drawWall(Gfx& g, int W) {
  const uint16_t edge = rgb(0xDADDF2), dark = rgb(0x1A1D3C);
  int before = 0;
  for (int y = 0; y < sill; y++) {
    const int h = half[y], x = W / 2;
    const uint16_t wall = rgb(mix(0x6A71A6, 0x3A4070, y / (float)sill));
    if (!h) {
      g.fillRect(0, y, W, 1, wall);
      continue;
    }
    const int step = before ? smaller(h, larger(2, h - before + 1)) : h;  // no gaps where it is flat
    g.fillRect(0, y, x - h, 1, wall);
    g.fillRect(x + h, y, W - x - h, 1, wall);
    g.fillRect(x - h - 1, y, step, 1, edge);
    g.fillRect(x + h + 1 - step, y, step, 1, edge);
    g.drawPixel(x - h - 2, y, dark);
    g.drawPixel(x + h + 1, y, dark);
    before = h;
  }
}

// ---------------------------------------------------------------------------
// Outside
// ---------------------------------------------------------------------------

// Where it gets to, see stopFor.
struct Stop {
  const char* name;
  Planet planet;
  int x, y, r;
};
const Stop ROUTE[] = {{"EARTH", Planet::Earth, 34, 52, 46},
                      {"MOON", Planet::Moon, 134, 46, 31},
                      {"MARS", Planet::Mars, 38, 47, 34},
                      {"JUPITER", Planet::Jupiter, 136, 54, 48},
                      {"SATURN", Planet::Saturn, 46, 42, 25}};

const uint32_t SPACE[] = {0x080A28, 0x1C1456, 0x3B1C74, 0x51246E};

// The sky over the pad goes by the time of day. It is never bright blue, which would look like
// an agent that needs you.
struct Hour {
  int until;
  bool stars;
  uint32_t sky[4], hills;
};
const Hour HOURS[] = {{5, true, {0x05071A, 0x0D1236, 0x1B2352, 0x3A3568}, 0x0C0B22},
                      {8, false, {0x2C2F66, 0x7A5C9C, 0xE58F8C, 0xFFD0A0}, 0x3A2750},
                      {17, false, {0x8A6F9E, 0xC98E96, 0xEDB892, 0xF9E0B4}, 0x7A4A58},
                      {21, true, {0x0B1440, 0x3A2F7C, 0x9A5C9E, 0xE88A72}, 0x241C48},
                      {24, true, {0x05071A, 0x0D1236, 0x1B2352, 0x3A3568}, 0x0C0B22}};

const Hour& hourFor(const Model& m) {
  const int hour = (int)(((int64_t)m.now + m.utcOffset) / 3600 % 24);
  const Hour* h = HOURS;
  while (hour >= h->until) h++;
  return *h;
}

// `up` goes from 0 on the pad to 1 in space.
void drawSky(Gfx& g, const Hour& hour, float up) {
  uint32_t colors[4];
  for (int i = 0; i < 4; i++) colors[i] = mix(hour.sky[i], SPACE[i], up);
  gradient(g, colors, 4, sill);
}

// Hills, and the tower that the rocket leans on, `lower` by so many pixels.
void drawPad(Gfx& g, int W, const Hour& hour, int lower) {
  const uint16_t beam = rgb(0xB4434B), step = rgb(0xD9626A), hills = rgb(hour.hills);
  g.setClipRect(0, 0, W, sill);
  if (LARGE_PANEL) {
    for (int x = 0; x < W; ++x) {
      const int ridge = 51 + 12 * sinf(x / 34.f) + 7 * sinf(x / 13.f) + 3 * sinf(x / 4.f);
      g.drawFastVLine(x, sill - ridge + lower, ridge, rgb(mix(hour.hills, hour.sky[2], .42f)));
    }
    for (int i = 0; i < 44; ++i) {
      const int x = 8 + i * 7, h = 27 + scramble(i) % 19;
      g.fillRect(x, sill - h + lower, 8, h, rgb(hour.hills));
      if (hour.stars && i % 3) g.fillRect(x + 2, sill - h + lower + 3, 2, 2, rgb(0xFFCF89));
    }
  }
  for (int x = 0; x < W; x++) {
    static uint8_t tall[PANEL_SHORT];
    if (!tall[x]) tall[x] = (uint8_t)(24 + 6 * sinf(x / 19.0f + 1) + 4 * sinf(x / 7.3f));
    g.fillRect(x, sill - tall[x] + lower, 1, tall[x], hills);
  }
  const int top = larger(46, sill - (LARGE_PANEL ? 136 : 84)) + lower;
  g.fillRect(22, top - 2, 2, sill - top + lower + 2, beam);
  g.fillRect(33, top - 2, 2, sill - top + lower + 2, beam);
  for (int y = top; y < sill; y += 11) {
    g.drawLine(24, y, 33, y + 9, beam);
    g.drawLine(33, y, 24, y + 9, beam);
    g.fillRect(22, y, 13, 1, step);
  }
  g.clearClipRect();
}

// They stream down, the nearer the faster. `hidden` says where something is in front of them.
template <typename Hidden>
void drawStars(Gfx& g, int W, int count, uint32_t ms, int speed, Hidden hidden) {
  const int span = sill + 24;
  for (int i = 0; i < count; i++) {
    const uint32_t r = scramble(i * 7919 + 17);
    const int depth = i % 5 == 0 ? 2 : i % 2;
    const int pace = depth == 0 ? 5 : depth == 1 ? 14 : 60 + (int)(r >> 5 & 31);  // pixels a second
    const int x = (int)(r % W);
    const int y = (int)(((r >> 8) % span + (uint64_t)ms * pace * speed / 100000) % span) - 12;
    if (depth < 2) {
      if (inWindow(W, x, y) && !hidden(x, y)) {
        g.drawPixel(x, y, rgb((ms / 400 + r) % 9 == 0 ? 0xFFFFFF : depth ? 0xAEB4DC : 0x5C6090));
      }
      continue;
    }
    const int length = 3 + 3 * speed / 100;
    for (int k = 0; k < length; k++) {
      if (inWindow(W, x, y + k) && !hidden(x, y + k)) {
        g.drawPixel(x, y + k, rgb(mix(0x2A2050, 0xE8ECFF, (k + 1.0f) / length)));
      }
    }
  }
}

// A planet on its way in or out, `higher` than its place by so many pixels. It takes too long to
// draw for that, so it is copied from the kept picture, where it is at its place.
void movePlanet(Gfx& g, int W, const Stop& stop, int higher) {
  for (int dy = -stop.r; dy <= stop.r; dy++) {
    const int from = stop.y + dy, to = from - higher;
    if (from < 0 || from >= sill || to < 0) continue;
    const int reach = stop.planet == Planet::Saturn ? stop.r * 2 : (int)sqrtf((float)(stop.r * stop.r - dy * dy));
    const int left = larger(0, stop.x - reach), right = smaller(W, stop.x + reach + 1);
    memcpy(rowOf(g, to) + left, kept + from * W + left, (right - left) * sizeof(uint16_t));
  }
}

// How much higher, when `part` of its way is still to go.
int stillToGo(const Stop& stop, float part) { return (int)(part * 2 * (stop.y + stop.r)); }

// Between the pad and space.
void drawClimb(Gfx& g, int W, const Model& m, const Stop& stop, float up) {
  const Hour& hour = hourFor(m);
  drawSky(g, hour, up);
  movePlanet(g, W, stop, stillToGo(stop, 1 - up));
  drawPad(g, W, hour, (int)(up * (sill + 40)));
  g.setClipRect(0, 0, W, sill);
  for (int i = 0; i < 8; i++) {  // through the clouds
    const uint32_t r = scramble(i + 40);
    const int x = (int)(r % W), y = (int)((up * 3.2f - 0.7f - 0.2f * i) * sill);
    const uint32_t color = mix(0xF4E8F0, SPACE[2], up);
    for (int k = -1; k <= 1; k++) {
      const float radius = 8 + (r >> (10 + 3 * k) & 7) - abs(k) * 2;
      stroke(g, x + k * 14, y + abs(k) * 4, x + k * 14, y + abs(k) * 4, radius, color);
    }
  }
  g.clearClipRect();
  drawWall(g, W);
}

// On to the next planet: a flash, the stars turn into streaks, and there it comes. `t` goes from
// 0 to 1.
void drawJump(Gfx& g, int W, const Stop& stop, float t, uint32_t ms) {
  drawSky(g, HOURS[0], 1);
  const float part = t < 0.45f ? 1 : (1 - t) / 0.55f;
  movePlanet(g, W, stop, stillToGo(stop, part * part));
  const float fast = 4 * t * (1 - t);
  for (int i = 0; i < 34; i++) {
    const uint32_t r = scramble(i * 7919 + 17);
    const int length = 4 + (int)(fast * (24 + (r >> 20 & 31))), span = sill + 60, x = (int)(r % W);
    const int y = (int)(((r >> 8) % span + (uint64_t)ms * (340 + (r >> 5 & 255)) / 1000) % span) - 60;
    for (int k = 0; k < length; k++) {
      if (inWindow(W, x, y + k)) g.drawPixel(x, y + k, rgb(mix(0x3B1C74, 0xF0F2FF, (k + 1.0f) / length)));
    }
  }
  if (t < 0.15f) box(g, 0, 0, W, sill, (int)(10 * (1 - t / 0.15f)), 0xFFFFFF);
  drawWall(g, W);
}

// Every now and then somebody else is out there.
void drawVisitor(Gfx& g, int W, uint32_t ms) {
  static const uint32_t SLOT = 40000, STAYS = 9000;
  const uint32_t at = ms % SLOT, who = scramble(ms / SLOT + 3) % 4;
  if (at >= STAYS || who == 3) return;
  const float t = at / (float)STAYS;
  if (who == 0) {  // a comet
    const float x = W + 30 - t * 2.4f * (W + 90), y = 12 + t * 2.4f * 62;
    if (x < -50) return;
    for (int i = 6; i >= 0; i--) {  // the tail first
      const float back = i * 6.5f, on = back + 6.5f;
      stroke(g, x + back, y - back * 0.25f, x + on, y - on * 0.25f, 2.4f - i * 0.3f,
             mix(0xFFFFFF, 0x3A3C9C, i / 6.0f));
    }
    stroke(g, x, y, x, y, 3, 0xFFFFFF);
  } else if (who == 1) {  // a flying saucer
    const float x = -16 + t * (W + 32), y = 40 + 9 * sinf(t * 11);
    stroke(g, x - 1.5f, y - 3.5f, x + 1.5f, y - 3.5f, 4, 0x8FF0DC);
    stroke(g, x - 9, y, x + 9, y, 2.8f, 0xAAB2E0);
    stroke(g, x - 5, y + 2.2f, x + 5, y + 2.2f, 1.6f, 0x666FAE);
    for (int i = -1; i <= 1; i++) {
      stroke(g, x + i * 6, y, x + i * 6, y, 1.1f, (int)(ms / 180 % 3) == i + 1 ? 0xFFE27A : 0x7A5A2A);
    }
  } else {  // a satellite
    const int x = W + 20 - (int)(t * (W + 40)), y = 30 + (int)(t * 14);
    g.drawFastHLine(x - 15, y, 31, rgb(0xAEB4DC));
    for (int side = -1; side <= 1; side += 2) {
      const int left = side < 0 ? x - 17 : x + 6;
      g.fillRect(left, y - 4, 12, 9, rgb(0x3557B8));
      g.drawFastHLine(left, y, 12, rgb(0x7F9BEA));
      g.drawFastVLine(left + 6, y - 4, 9, rgb(0x7F9BEA));
    }
    roundBox(g, x - 4, y - 5, x + 4, y + 6, 2, 0xD8DBEE);
    g.drawFastVLine(x, y - 9, 4, rgb(0xAEB4DC));
    if (ms % 1200 < 300) stroke(g, x, y - 10, x, y - 10, 1.4f, 0xFF5A4F);
  }
  drawWall(g, W);
}

// ---------------------------------------------------------------------------
// Inside
// ---------------------------------------------------------------------------

void drawChair(Gfx& g, int cx, int floorY, int size) {
  const int wide = size * 62 / 100, top = floorY - size * 112 / 100, bottom = floorY + 8;
  g.setClipRect(0, 0, g.width(), sill);
  roundBox(g, cx - wide, top, cx + wide, bottom, 12, 0x14173A);
  roundBox(g, cx - wide + 2, top + 2, cx + wide - 2, bottom, 10, 0x9C3340);
  roundBox(g, cx - wide + 7, top + 7, cx + wide - 7, bottom, 7, 0x74232F);
  g.clearClipRect();
}

constexpr int DESK = LARGE_PANEL ? 56 : 41;  // height of the row of instruments, with a display in it

void drawDesk(Gfx& g, int W) {
  shade(g, sill, sill + DESK, 0x4A5188, 0x262B54);
  roundBox(g, 7, sill + 6, W - 7, sill + DESK - 3, 6, 0x767DB2);
  roundBox(g, 8, sill + 7, W - 8, sill + DESK - 4, 5, 0x080B1C);
}

// The ledge between that and the window, with lamps on it.
void drawLedge(Gfx& g, int W, uint32_t ms) {
  static const uint32_t COLORS[] = {0xFF5A4F, 0xFFC247, 0x57D98A, 0x6FB7FF};
  box(g, 0, sill - 4, W, sill + 2, 16, 0xAEB4DC);
  box(g, 0, sill + 2, W, sill + 4, 16, 0x30365F);
  for (int i = 0; i < 8; i++) {
    const uint32_t color = COLORS[i & 3];
    const int x = i < 4 ? 8 + i * 7 : W - 8 - (7 - i) * 7;
    const bool on = scramble(ms / 420 + i * 13) % 3;
    stroke(g, x, sill, x, sill, 1.5f, on ? color : mix(color, 0x30365F, 0.7f));
  }
}

// What the display in the row of instruments says: a number with a word, or just words.
void drawDisplay(Gfx& g, int W, int number, const char* words, uint32_t color, bool check = false) {
  char num[8] = "";
  if (number) snprintf(num, sizeof(num), "%d", number);
  const lgfx::IFont* big = number > 9 ? BOLD12 : BOLD18;
  const int checkW = check ? 20 : 0, numW = number ? widthOf(g, num, big) + 7 : 0;
  const lgfx::IFont* font = BOLD12;
  if (checkW + numW + widthOf(g, words, font) > W - 26) font = BOLD;
  if (LARGE_PANEL && widthOf(g, words, BOLD18) + checkW + numW < W - 54) font = BOLD18;
  const int base = sill + DESK - (LARGE_PANEL ? 13 : number ? 7 : 11);
  int x = (W - checkW - numW - widthOf(g, words, font)) / 2;
  if (LARGE_PANEL && x > 45) {
    for (int i = 0; i < 4; ++i) {
      const uint16_t ink = rgb(mix(0x45527F, 0x9BAAE0, i / 4.f));
      for (int edge : {21 + i * 5, W - 24 - i * 5})
        g.fillRect(edge, sill + 27 - i * 2, 3, 6 + 4 * i, ink);
    }
  }
  if (check) {
    stroke(g, x + 1, base - 7, x + 5, base - 2, 1.6f, C_FINISHED);
    stroke(g, x + 5, base - 2, x + 13, base - 13, 1.6f, C_FINISHED);
    x += checkW;
  }
  text(g, num, x, base, big, color, textdatum_t::baseline_left);
  text(g, words, x + numW, base, font, color, textdatum_t::baseline_left);
}

// Something the companion says.
void drawRemark(Gfx& g, int W, const char* words) {
  const lgfx::IFont* font = widthOf(g, words, SMALL) <= W - 24 ? SMALL : TINY;
  text(g, words, W / 2, sill + (LARGE_PANEL ? 36 : 27), font, C_BUDDY, textdatum_t::baseline_center);
}

// ---------------------------------------------------------------------------
// Fuel
// ---------------------------------------------------------------------------

uint32_t fuelColor(const Gauge& gauge, const Model& m) {
  if (!m.linkUp || !gauge.limit) return C_DIM;
  const float used = usedOf(*gauge.limit, m.now);
  return used >= CRIT_PCT ? C_RED : used >= WARN_PCT ? C_AMBER : gauge.account->color;
}

// How far a rounded end with radius `r` stands back in its `i`th row.
int standsBack(int r, int i) {
  if (i >= r) return 0;
  const float u = r - i - 0.5f;
  return r - (int)lroundf(sqrtf(r * r - u * u));
}

// Its surface is never quite still. `at` goes from 0 to 15 and round again.
int ripple(uint32_t at) {
  static const int8_t WAVE[] = {0, 1, 1, 2, 2, 2, 1, 1, 0, -1, -1, -2, -2, -2, -1, -1};
  return WAVE[at & 15];
}

void drawEmptyTank(Gfx& g, int x0, int y0, int x1, int y1, int r) {
  roundBox(g, x0 - 2, y0 - 2, x1 + 2, y1 + 2, r + 2, 0x7A81B4);
  roundBox(g, x0, y0, x1, y1, r, 0x0A0D20);
}

void drawBubbles(Gfx& g, int x0, int x1, int top, int bottom, uint32_t color, uint32_t ms, uint32_t seed) {
  if (x1 - x0 < 8 || bottom - top < 6) return;
  for (int i = 0; i < 5; i++) {
    const uint32_t r = scramble(i * 37 + seed);
    const float x = x0 + 2 + r % (x1 - x0 - 4);
    const float y = bottom - 2 - (ms / (50 + r % 40) + r) % (bottom - top - 4);
    stroke(g, x, y, x, y, 0.8f + (r >> 9 & 1) * 0.5f, color);
  }
}

// Lying down, under the decks.
constexpr int FLAT = LARGE_PANEL ? 29 : 21;
constexpr int TANK_PITCH = FLAT + 5;

void fillFlatTank(Gfx& g, int x0, int y0, int x1, const Gauge& gauge, const Model& m) {
  const int left = percentLeft(gauge, m.now);
  const uint32_t color = fuelColor(gauge, m);
  const int edge = x0 + (x1 - x0) * left / 100;
  for (int i = 0; i < FLAT && left; i++) {
    const int in = standsBack(FLAT / 2, smaller(i, FLAT - 1 - i));
    const int moving = left < 100 ? ripple(i * 2 + m.ms / 110) / 2 : 0;
    const int end = smaller(x1 - in, edge + moving);
    if (end <= x0 + in) continue;
    const float dark = i == 2 ? 0 : i < FLAT / 2 ? 0.16f : 0.32f;
    box(g, x0 + in, y0 + i, end, y0 + i + 1, 16, mix(color, 0x000000, dark));
    if (left < 100) g.drawPixel(end - 1, y0 + i, rgb(mix(color, 0xFFFFFF, 0.55f)));
  }
  drawBubbles(g, x0 + 6, edge - 4, y0 + 2, y0 + FLAT - 1, mix(color, 0xFFFFFF, 0.35f), m.ms, x0 + y0);
  const int base = y0 + (LARGE_PANEL ? 21 : 16);
  text(g, gauge.name, x0 + 11, base + 4, LARGE_PANEL ? BOLD : TINY, C_TEXT, textdatum_t::bottom_left);
  char note[16];
  if (warnsSoon(gauge, m, note, sizeof(note))) {
    text(g, note, x1 - 10, base, SMALL, C_TEXT, textdatum_t::baseline_right);
  } else if (gauge.limit) {
    snprintf(note, sizeof(note), "%d%%", left);
    text(g, "left", x1 - 9, base + 4, TINY, 0xD4D8EE, textdatum_t::bottom_right);
    text(g, note, x1 - 13 - widthOf(g, "left", TINY), base, BOLD, C_TEXT, textdatum_t::baseline_right);
  } else {
    text(g, "--", x1 - 10, base, SMALL, C_SUB, textdatum_t::baseline_right);
  }
}

// Standing, while it is on the pad.
constexpr int TALL_R = 14;

void fillTallTank(Gfx& g, int x0, int y0, int x1, int y1, const Gauge& gauge, const Model& m) {
  const Provider& p = *gauge.account;
  const Window* limit = gauge.limit;
  const int left = percentLeft(gauge, m.now);
  const uint32_t color = fuelColor(gauge, m);
  const int cx = (x0 + x1) / 2;
  if (left) {
    const int top = left == 100 ? y0 - 3 : y1 - (y1 - y0) * left / 100;
    const uint32_t shades[] = {mix(color, 0, 0.12f), mix(color, 0, 0.26f), mix(color, 0, 0.42f)};
    const uint16_t foam = rgb(mix(color, 0xFFFFFF, 0.5f));
    const int bright = x0 + 13, dim = x1 - 13;
    const int even = larger(top + 3, y0 + TALL_R);  // below this, all columns are alike
    for (int x = x0; x < x1; x++) {
      const int in = standsBack(TALL_R, smaller(x - x0, x1 - 1 - x));
      const int from = larger(y0 + in, top + ripple(x * 2 / 5 + m.ms / 150)), to = smaller(y1 - in, even);
      if (from >= to) continue;
      g.fillRect(x, from, 1, to - from, rgb(shades[x < bright ? 0 : x < dim ? 1 : 2]));
      if (left < 100) g.drawPixel(x, from, foam);
    }
    auto rows = [&](int from, int to, int in) {
      if (from >= to) return;
      box(g, x0 + in, from, larger(bright, x0 + in), to, 16, shades[0]);
      box(g, bright, from, dim, to, 16, shades[1]);
      box(g, dim, from, larger(dim, x1 - in), to, 16, shades[2]);
    };
    rows(even, y1 - TALL_R, 0);
    for (int y = larger(even, y1 - TALL_R); y < y1; y++) rows(y, y + 1, standsBack(TALL_R, y1 - 1 - y));
    drawBubbles(g, x0 + 10, x1 - 10, larger(y0 + 8, top + 4), y1 - 4, mix(color, 0xFFFFFF, 0.32f), m.ms, x0);
  }

  if (LARGE_PANEL) {
    for (int i = 1; i < 10; ++i) {
      const int y = y1 - (y1 - y0) * i / 10;
      const int len = i == 5 ? 12 : 6;
      g.drawFastHLine(x0 + 2, y, len, rgb(0xA7B8D2));
      g.drawFastHLine(x1 - len - 2, y, len, rgb(0xA7B8D2));
    }
  }
  // Its name, with a check while an agent there has finished and is ready for another prompt.
  const bool ready = m.linkUp && p.ready && gauge.ofAccount();
  const int nameX = cx + (ready ? 8 : 0);
  if (ready) drawMark(g, nameX - widthOf(g, gauge.name, LARGE_PANEL ? BOLD : TINY) / 2 - 8, y0 + (LARGE_PANEL ? 19 : 12), true, 0);
  text(g, gauge.name, nameX, y0 + (LARGE_PANEL ? 25 : 17), LARGE_PANEL ? BOLD : TINY, 0xE4E7F6, textdatum_t::baseline_center);

  char note[20] = "";
  uint32_t noteColor = 0xC9CDE6;
  if (!limit) {
    drawWrapped(g, p.status[0] ? p.status : "no data", cx, (y0 + y1) / 2 + 8, x1 - x0 - 4, 15, TINY, C_SUB);
  } else {
    snprintf(note, sizeof(note), "%d%%", left);
    for (int i = 1; i >= 0; i--) {  // with a shadow, as the surface may be right behind it
      const int y = (y0 + y1) / 2 + 11 + i;
      text(g, note, cx + i, y, LARGE_PANEL ? BOLD18 : BOLD12, i ? 0x0A0D20 : C_TEXT, textdatum_t::baseline_center);
      text(g, "left", cx + i, y + (LARGE_PANEL ? 23 : 16), LARGE_PANEL ? SMALL : TINY, i ? 0x0A0D20 : C_TEXT, textdatum_t::baseline_center);
    }
    note[0] = '\0';
    if (gauge.ofAccount()) text(g, limit->label, cx, y1 - (LARGE_PANEL ? 13 : 9), LARGE_PANEL ? BOLD : TINY, 0xE4E7F6, textdatum_t::baseline_center);
  }
  // Below it, when there will be more, or how old the numbers are.
  if (limit && p.fetchedAt && m.now >= p.fetchedAt + STALE_SECS) {
    fmtAge(m.now - p.fetchedAt, note, sizeof(note));
  } else if (limit && m.linkUp && runsOut(*limit, m.now) && takeTurns(m)) {
    fmtRunsOut(*limit, m.now, note, sizeof(note));
    noteColor = C_AMBER;
  } else if (limit && limit->resetsAt > m.now) {
    char time[12];
    fmtCountdown((int32_t)(limit->resetsAt - m.now), time, sizeof(time), true);
    snprintf(note, sizeof(note), "full in %s", time);
  }
  text(g, note, cx, g.height() - (LARGE_PANEL ? 12 : 7), LARGE_PANEL ? SMALL : TINY, noteColor, textdatum_t::baseline_center);
}

// ---------------------------------------------------------------------------
// The crew: a kitten at its screen for every project
// ---------------------------------------------------------------------------

void drawCrew(Gfx& g, float x, float floorY, float k, uint32_t fur, uint32_t ms, bool resting) {
  const uint32_t shadow = mix(fur, 0x000000, 0.28f), ink = 0x1A1420;
  const float wag = ripple(ms / 112) * 0.8f * k;
  stroke(g, x - 4 * k, floorY - 1.5f * k, x - 8.5f * k, floorY - 5 * k + wag, 1.3f * k, shadow);
  roundBox(g, x - 4.8f * k, floorY - 9 * k, x + 4.8f * k, floorY, 4 * k, shadow);
  const float y = floorY - 12.2f * k + (resting ? 1.5f : ms % 640 < 320 ? 0 : 0.8f) * k;
  for (int side = -1; side <= 1; side += 2) {
    triangle(g, x + side * 6.6f * k, y + k, x + side * 6.2f * k, y - 8.4f * k, x + side * 0.6f * k, y - 4 * k, fur);
  }
  stroke(g, x - 1.8f * k, y, x + 1.8f * k, y, 5.4f * k, fur);
  const bool shut = (ms + (uint32_t)(x * 77 + floorY * 31)) % 3700 < 130;
  for (int side = -1; side <= 1; side += 2) {
    if (resting) {
      stroke(g, x + side * 3.4f * k, y, x + side * 1.4f * k, y, 0.5f * k, ink);
    } else {
      const float eye = x + (side * 2.5f + 0.9f) * k, tall = shut ? 0 : 1.1f * k;
      stroke(g, eye, y - tall, eye, y + tall, 0.85f * k, ink);
    }
  }
  if (resting) return;
  stroke(g, x + 4 * k, floorY - 5.5f * k, x + 8.3f * k, floorY - (ms % 300 < 150 ? 6.2f : 4.8f) * k, 1.5f * k, fur);
}

void drawBench(Gfx& g, float x, float floorY, float k, bool on) {
  static const uint32_t METAL = 0x6A71A6;
  const float top = floorY - 4 * k;
  roundBox(g, x - 1.5f * k, top, x + 13 * k, top + 1.8f * k, 0.8f * k, METAL);
  roundBox(g, x + 9.6f * k, top, x + 11.2f * k, floorY, 0.4f * k, METAL);
  roundBox(g, x + 3.2f * k, top - 10.5f * k, x + 13 * k, top - 1.2f * k, 1.4f * k, 0x30344E);
  roundBox(g, x + 4.2f * k, top - 9.5f * k, x + 12 * k, top - 2.2f * k, 0.8f * k, on ? 0x0C1424 : 0x181B2E);
}

// Lines of code go by on its screen.
void drawCode(Gfx& g, float x, float floorY, float k, uint32_t light, uint32_t ms) {
  const float top = floorY - 12.6f * k;
  for (int i = 0; i < 4; i++) {
    const uint32_t r = scramble(ms / 260 + i + (uint32_t)floorY * 7);
    const int length = larger(1, (int)((2 + r % 4) * k * 0.9f));
    g.fillRect((int)(x + 5.2f * k) + (int)(r >> 4 & 1), (int)(top + i * 1.75f * k), length, 1, rgb(i == 3 ? 0xFFFFFF : light));
  }
}

// ---------------------------------------------------------------------------
// Decks
// ---------------------------------------------------------------------------

int deckHeight(int decks) {
  if (LARGE_PANEL) {
    static const uint8_t heights[] = {82, 82, 74, 61, 49, 42, 36};
    return heights[smaller(decks, 6)];
  }
  static const uint8_t TALL[] = {50, 50, 46, 39, 31, 25, 21};
  return TALL[smaller(decks, 6)];
}
constexpr int FLOOR = 3;  // of a deck

float crewSize(int deck) {
  if (LARGE_PANEL) return deck / 23.0f;
  return deck >= 46 ? 1.6f : deck >= 39 ? 1.42f : deck >= 31 ? 1.1f : deck >= 25 ? 0.92f : 0.76f;
}

void drawEmptyDeck(Gfx& g, int W, int top, int deck, bool lit, bool bench, uint32_t light) {
  const int floorY = top + deck - FLOOR;
  const float k = crewSize(deck);
  shade(g, top, floorY, lit ? 0x1D2350 : 0x11142F, lit ? 0x2B2F63 : 0x181C3C);
  g.setClipRect(0, top, W, deck - FLOOR);
  if (lit) glow(g, (int)(8 + 17 * k), (int)(floorY - 9 * k), (int)(40 * k), light, 0.62f);
  const uint16_t ladder = rgb(0x2F3768);
  g.fillRect(W - 17, top, 1, deck, ladder);
  g.fillRect(W - 8, top, 1, deck, ladder);
  for (int y = top + 2; y < floorY; y += 5) g.fillRect(W - 17, y, 10, 1, ladder);
  if (bench) drawBench(g, 7 + 18 * k, floorY, k, lit);
  g.clearClipRect();
  g.fillRect(0, floorY, W, 1, rgb(0xC5CAE8));
  g.fillRect(0, floorY + 1, W, FLOOR - 1, rgb(0x5C6396));
}

void fillDeck(Gfx& g, int W, int top, int deck, const Job& job, int index, const Model& m) {
  const int floorY = top + deck - FLOOR;
  const float k = crewSize(deck);
  const uint32_t color = m.prov[job.prov].color, ms = m.ms + index * 410;
  g.setClipRect(0, top, W, deck - FLOOR);
  if (!job.ready) drawCode(g, 7 + 18 * k, floorY, k, color, ms);
  drawCrew(g, 7 + 12.5f * k, floorY, k, job.ready ? mix(color, 0x3A3F5C, 0.45f) : color, ms, job.ready);
  if (job.ready) {
    const int up = ms / 60 % 14;
    text(g, "z", (int)(9 + 21 * k), floorY - 9 - up / 2, TINY, mix(0xAEB6EE, 0x181C3C, up / 14.0f), textdatum_t::bottom_left);
  }
  g.clearClipRect();

  char took[10] = "", note[24];
  if (!job.ready && job.since && m.now >= job.since) fmtElapsed(m.now - job.since, took, sizeof(took));
  if (job.count > 1) {
    snprintf(note, sizeof(note), job.ready ? "%u ready" : took[0] ? "x%u  %s" : "x%u", (unsigned)job.count, took);
  } else {
    strlcpy(note, job.ready ? "ready" : took, sizeof(note));
  }
  const uint32_t noteColor = job.ready ? C_FINISHED : mix(color, 0xFFFFFF, 0.5f), nameColor = job.ready ? C_SUB : C_TEXT;
  const int x = 7 + (int)(33 * k), room = W - 4 - x, mid = top + (deck - FLOOR) / 2;
  if (LARGE_PANEL) {
    const int width = room - 20;
    const int extra = note[0] ? widthOf(g, note, SMALL) + 8 : 0;
    if (deck >= 48 && extra && widthOf(g, job.project, BOLD) > width - extra) {
      scrollText(g, job.project, x, mid - 2, width, BOLD, nameColor, m.ms);
      text(g, note, x, mid + 17, TINY, noteColor, textdatum_t::baseline_left);
    } else {
      scrollText(g, job.project, x, mid + 6, width - extra, BOLD, nameColor, m.ms);
      text(g, note, W - 24, mid + 6, SMALL, noteColor, textdatum_t::baseline_right);
    }
  } else if (deck >= 31) {  // one under the other
    const int apart = deck >= 39 ? 1 : 0;
    scrollText(g, job.project, x, mid - 1 - apart, room, SMALL, nameColor, m.ms);
    text(g, note, x, mid + 15 + 3 * apart, TINY, noteColor, textdatum_t::bottom_left);
  } else {
    text(g, note, W - 8, mid + 9, TINY, noteColor, textdatum_t::bottom_right);
    scrollText(g, job.project, x, mid + 5, room - widthOf(g, note, TINY) - 5, SMALL, nameColor, m.ms);
  }
}

}  // namespace

// ---------------------------------------------------------------------------
// The two screens
// ---------------------------------------------------------------------------

void drawFlight(Gfx& g, int W, int H, const Model& m) {
  const int total = totalRunning(m), cx = W / 2;
  const bool done = total == 0;
  Gauge gauges[MAX_GAUGES];
  const int tanks = gaugesFor(m, gauges);
  const int decks = m.nJobs + (m.moreJobs ? 1 : 0), deck = deckHeight(decks);
  const int hold = H - 5 - TANK_PITCH * tanks, top = hold - decks * deck;  // where the tanks and decks begin
  shapeWindow(W, top - DESK);
  Stop stop = ROUTE[m.stop];
  if (LARGE_PANEL) {
    stop.x = stop.x < 86 ? 56 : W - 56;
    stop.y = smaller(sill / 2, 78);
    stop.r = smaller(stop.r * 3 / 2, sill / 2 - 3);
  }

  Sum sum;
  sum << 1 << decks << tanks << m.stop << m.nJobs;
  for (int i = 0; i < m.nJobs; i++) sum << m.jobs[i].ready << m.prov[m.jobs[i].prov].color;
  still(g, sum, [&] {
    drawSky(g, HOURS[0], 1);
    drawPlanet(g, stop.x, stop.y, stop.r, stop.planet);
    drawWall(g, W);
    drawDesk(g, W);
    for (int i = 0; i < decks; i++) {
      const bool used = i < m.nJobs, lit = used && !m.jobs[i].ready;
      drawEmptyDeck(g, W, top + i * deck, deck, lit, used, lit ? m.prov[m.jobs[i].prov].color : 0);
    }
    shade(g, hold, H, 0x23284E, 0x0E1126);
    for (int i = 0; i < tanks; i++) drawEmptyTank(g, 9, hold + 5 + i * TANK_PITCH, W - 9, hold + 5 + i * TANK_PITCH + FLAT, FLAT / 2);
  });

  const float up = altitude(m);
  const uint32_t under = m.ms - m.stopMs;  // way to the next planet
  const bool jumps = up == 1 && under < JUMP_MS;
  if (up < 1) drawClimb(g, W, m, stop, up);
  if (jumps) drawJump(g, W, stop, under / (float)JUMP_MS, m.ms);
  const int speed = 70 + 45 * smaller(total, 6);
  drawStars(g, W, up < 0.4f || jumps ? 0 : (int)(54 * (up - 0.4f) / 0.6f), m.ms, speed, [&](int x, int y) {
    const int dx = x - stop.x, dy = y - stop.y + (int)((1 - up) * 2 * (stop.y + stop.r)), r = stop.r + 1;
    const int away = dx * dx + dy * dy;
    return away < r * r || (stop.planet == Planet::Saturn && away < 5 * r * r);
  });
  if (up == 1 && !jumps) drawVisitor(g, W, m.ms);
  if (m.doneUntil) drawConfetti(g, W, 0, sill, m.ms);

  // The engines shake everything on the way up.
  const int shake = !done && up > 0.01f && up < 0.75f ? (int)(scramble(m.ms / 40) % 3) - 1 : 0;
  const int size = smaller(LARGE_PANEL ? 115 : 74, (sill - 14) * 100 / 158);
  drawChair(g, cx + shake, sill - 2, size);
  BuddyLook look = lookFor(m, m.doneUntil ? Mood::Happy : done || m.cheerUntil || m.greetUntil ? restingMood(m) : Mood::Work);
  look.accent = workColor(m);
  look.agents = total;
  look.background = 0x74232F;
  drawBuddy(g, cx + shake, sill - 3, size, look);

  drawLedge(g, W, m.ms);
  if (m.doneUntil) {
    drawDisplay(g, W, 0, "ALL DONE", C_TEXT, true);
  } else if (done || up < 1) {
    drawDisplay(g, W, 0, done ? "LANDING" : "LIFT-OFF!", C_TEXT);
  } else if (under < HELLO_MS) {
    char hello[16];
    snprintf(hello, sizeof(hello), "HELLO %s", stop.name);
    drawDisplay(g, W, 0, hello, C_TEXT);
  } else {
    drawDisplay(g, W, total, "RUNNING", C_TEXT);
  }
  for (int i = 0; i < m.nJobs; i++) fillDeck(g, W, top + i * deck, deck, m.jobs[i], i, m);
  if (m.moreJobs) {
    char more[16];
    snprintf(more, sizeof(more), "+%u more", (unsigned)m.moreJobs);
    text(g, more, cx, top + m.nJobs * deck + deck / 2 + 4, TINY, C_SUB, textdatum_t::baseline_center);
  }
  for (int i = 0; i < tanks; i++) fillFlatTank(g, 9, hold + 5 + i * TANK_PITCH, W - 9, gauges[i], m);
}

void drawParked(Gfx& g, int W, int H, const Model& m) {
  static const int SIZE = LARGE_PANEL ? 110 : 62;
  const int cx = W / 2;
  shapeWindow(W, LARGE_PANEL ? 203 : 116);
  Gauge gauges[MAX_GAUGES];
  const int tanks = gaugesFor(m, gauges);
  const int tankTop = sill + DESK + 9, tankBottom = H - (LARGE_PANEL ? 38 : 25);
  const int tankW = LARGE_PANEL ? (tanks < 2 ? 170 : 124) : (tanks < 2 ? 104 : 66);
  const int inset = LARGE_PANEL ? 19 : 13;
  auto tankLeft = [&](int i) { return tanks < 2 ? cx - tankW / 2 : i ? W - inset - tankW : inset; };
  const Hour& hour = hourFor(m);

  Sum sum;
  sum << 2 << tanks << (uint32_t)hour.until;
  still(g, sum, [&] {
    drawSky(g, hour, 0);
    if (LARGE_PANEL) {
      glow(g, W - 64, 60, 59, hour.stars ? 0x8275DA : 0xFFF0C8, 0.56f);
      if (hour.stars) drawPlanet(g, W - 64, 60, 23, Planet::Moon);
      else g.fillCircle(W - 64, 60, 21, rgb(0xFFF2D0));
    } else if (hour.stars) drawPlanet(g, 134, 38, 13, Planet::Moon);
    else glow(g, 128, 40, 44, 0xFFF0C8, 0.9f), stroke(g, 128, 40, 128, 40, 11, 0xFFF6DC);
    drawPad(g, W, hour, 0);
    drawWall(g, W);
    drawDesk(g, W);
    shade(g, sill + DESK, H, 0x23284E, 0x0E1126);
    for (int i = 0; i < tanks; i++) drawEmptyTank(g, tankLeft(i), tankTop, tankLeft(i) + tankW, tankBottom, TALL_R);
  });
  if (hour.stars) {
    for (int i = 0; i < (LARGE_PANEL ? 60 : 18); i++) {
      const uint32_t r = scramble(i * 31 + 5);
      const int x = (int)(r % W), y = 6 + (int)((r >> 9) % (LARGE_PANEL ? 121 : 46));
      const int dx = x - (LARGE_PANEL ? W - 64 : 134), dy = y - (LARGE_PANEL ? 60 : 38);
      if ((m.ms / 500 + r) % 9 && inWindow(W, x, y) && dx * dx + dy * dy > (LARGE_PANEL ? 600 : 200)) g.drawPixel(x, y, rgb(0xC9D2FF));
    }
  }

  // Now and then the companion has something to say, or a firefly comes by.
  static const uint32_t SLOT = 16000, SPEAKS_AT = 2000, SPEAKS = 5500;
  const uint32_t at = m.ms % SLOT, luck = scramble(m.ms / SLOT) % 10;
  BuddyLook look = lookFor(m, restingMood(m));
  look.background = 0x74232F;
  char says[20] = "";
  if (m.greetUntil && look.mood == Mood::Alert) {
    strlcpy(says, "welcome back!", sizeof(says));
  } else if (look.mood == Mood::Calm && luck < 6 && at >= SPEAKS_AT && at < SPEAKS_AT + SPEAKS) {
    remark(m, scramble(m.ms / SLOT + 77), says, sizeof(says));
  } else if (look.mood == Mood::Calm && luck >= 8) {
    look.firefly = at / (float)SLOT;
  }
  drawChair(g, cx, sill - 2, SIZE);
  drawBuddy(g, cx, sill - 3, SIZE, look);

  drawLedge(g, W, m.linkUp ? m.ms : 0);
  int ready = 0;
  for (const Provider& p : m.prov) ready += p.present ? p.ready : 0;
  if (!m.linkUp) {
    drawDisplay(g, W, 0, "NO SIGNAL", C_SUB);
  } else if (says[0]) {
    drawRemark(g, W, says);
  } else if (ready) {
    drawDisplay(g, W, ready, "READY", C_TEXT, true);
  } else if (fullest(m) >= CRIT_PCT) {
    drawDisplay(g, W, 0, "LOW FUEL", C_RED);
  } else {
    drawDisplay(g, W, 0, "ON THE PAD", C_TEXT);
  }
  for (int i = 0; i < tanks; i++) fillTallTank(g, tankLeft(i), tankTop, tankLeft(i) + tankW, tankBottom, gauges[i], m);
}
