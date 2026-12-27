// Draws the game in tower.h: a building that starts in a meadow and may end up in space.
#include <math.h>
#include <stdio.h>

#include "screens.h"

namespace {

// Where things are on the screen. The camera stays put until the building has reached its
// resting height, and then follows it up.
struct View {
  int W, H;
  float cx;
  int tall;      // height of one floor
  float rest;    // y of the top of the building once the camera moves
  float ground;  // y of the ground before it does
  float climb;   // the floor the camera is at; goes up smoothly
  float shift;   // how far the ground has sunk by then

  float top(float floor) const { return ground - (floor + 1) * tall + shift; }
  // Things further away pass by at half the speed.
  float far(float floor) const { return rest - (floor - climb) * tall * 0.5f; }
};

View viewOf(const Tower& game, int W, int H) {
  View v;
  v.W = W, v.H = H;
  const bool landscape = W > H;
  v.cx = W / 2.0f;
  v.tall = LARGE_PANEL ? 21 : landscape ? 13 : 16;
  v.rest = LARGE_PANEL ? 152 : landscape ? 98 : 138;
  v.ground = landscape ? H - 12 : H - 30;
  v.climb = game.floors();
  if (game.phase() == Tower::Phase::Land) {
    const float t = game.age() / (float)Tower::LAND_MS;
    v.climb -= (1 - t) * (1 - t);
  }
  v.shift = fmaxf(0, v.rest - (v.ground - (v.climb + 1) * v.tall));
  return v;
}

// ---------------------------------------------------------------------------
// Background
// ---------------------------------------------------------------------------

struct Sky {
  uint32_t colors[3];  // at the top, in the middle and at the bottom

  uint32_t at(float y) const {  // 0 at the top, 1 at the bottom
    return y < 0.5f ? mix(colors[0], colors[1], y * 2) : mix(colors[1], colors[2], y * 2 - 1);
  }
};

// The sky by the time the building has so many floors.
Sky skyAt(float floor) {
  static const struct {
    float floor;
    Sky sky;
  } SKIES[] = {
      {0, {{0x2F78D8, 0x66AEEA, 0xB4E2F8}}},   // day
      {9, {{0x2F6BCB, 0x7FA8EC, 0xE9D9F2}}},
      {16, {{0x2C4CA6, 0x9A78CF, 0xFFB79A}}},  // evening
      {26, {{0x1A1A52, 0x5B3488, 0xD0648F}}},
      {38, {{0x070718, 0x15143E, 0x3A2A6E}}},  // night
      {62, {{0x000000, 0x04040C, 0x10102C}}},
  };
  const int last = sizeof(SKIES) / sizeof(SKIES[0]) - 1;
  int i = 0;
  while (i < last && floor >= SKIES[i + 1].floor) i++;
  if (i == last) return SKIES[i].sky;
  const float t = (floor - SKIES[i].floor) / (SKIES[i + 1].floor - SKIES[i].floor);
  Sky sky;
  for (int c = 0; c < 3; c++) sky.colors[c] = mix(SKIES[i].sky.colors[c], SKIES[i + 1].sky.colors[c], t);
  return sky;
}

void dot(Gfx& g, float x, float y, float r, uint32_t c) { stroke(g, x, y, x, y, r, c); }

void drawStars(Gfx& g, const View& v, const Sky& sky, uint32_t ms) {
  const float dark = (v.climb - 18) / 14;
  if (dark <= 0) return;
  for (int i = 0; i < 34; i++) {
    const uint32_t r = scramble(i + 301);
    const float x = r % v.W;
    const float y = fmodf((r >> 10) % v.H + v.shift * 0.2f, v.H);
    const bool twinkle = (ms / 700 + i) % 11 == 0;
    const float bright = fminf(1, dark) * (twinkle ? 0.4f : 0.65f + (r >> 28) / 45.0f);
    dot(g, x, y, r % 7 == 0 ? 1.3f : 0.8f, mix(sky.at(y / v.H), C_TEXT, bright));
  }
}

void drawCloud(Gfx& g, float x, float y, float size, uint32_t c) {
  stroke(g, x - 13 * size, y, x + 13 * size, y, 5 * size, c);
  dot(g, x - 5 * size, y - 5 * size, 7 * size, c);
  dot(g, x + 6 * size, y - 3 * size, 5.5f * size, c);
}

void drawGround(Gfx& g, const View& v) {
  const float y = v.ground + v.shift;
  if (y > v.H + 40) return;
  g.setClipRect(0, 0, v.W, (int)y);  // the rest of the hills is behind the meadow
  dot(g, v.W * 0.06f, y + 42, 62, 0x69BF72);
  dot(g, v.W * 0.97f, y + 50, 74, 0x7ACB7C);
  g.clearClipRect();
  if (y < v.H) g.fillRect(0, (int)y, v.W, v.H - (int)y, rgb(0x4FA85B));
  // Two trees.
  for (int side = -1; side <= 1; side += 2) {
    const float x = v.cx + side * v.W * 0.4f, s = side < 0 ? 1.0f : 0.8f;
    stroke(g, x, y + 3, x, y - 10 * s, 1.8f, 0x8A5A3B);
    dot(g, x, y - 17 * s, 9 * s, 0x2F8F4E);
    dot(g, x - 3 * s, y - 20 * s, 4 * s, 0x45A862);
  }
}

// Something to look out for on the way up. `y` is where its middle is.
void drawSights(Gfx& g, const View& v, const Sky& sky, uint32_t ms) {
  static const struct {
    float floor, x, size;
  } CLOUDS[] = {{7, 0.2f, 0.9f}, {10, 0.85f, 1.2f}, {13.5f, 0.12f, 1.1f}, {17, 0.8f, 0.8f}, {20, 0.3f, 1.3f}};
  for (const auto& c : CLOUDS) {
    const float y = v.far(c.floor);
    if (y < -20 || y > v.H + 20) continue;
    const float drift = sinf(ms % 60000 / 60000.0f * 6.2832f + c.floor) * 12;
    drawCloud(g, v.W * c.x + drift, y, c.size, mix(sky.colors[2], C_TEXT, 0.75f));
  }
  float y = v.far(11);  // a pair of birds
  if (y > -10 && y < v.H + 10) {
    for (int i = 0; i < 2; i++) {
      const float x = fmodf(ms / 40.0f + i * 16, v.W + 40) - 20;
      const float flap = sinf(ms % 600 / 600.0f * 6.2832f + i) * 3;
      stroke(g, x - 6, y - flap + i * 7, x, y + i * 7, 0.9f, 0x2B2B40);
      stroke(g, x, y + i * 7, x + 6, y - flap + i * 7, 0.9f, 0x2B2B40);
    }
  }
  y = v.far(19);  // a hot-air balloon
  if (y > -30 && y < v.H + 30) {
    const float x = v.W * 0.8f + sinf(ms % 9000 / 9000.0f * 6.2832f) * 5;
    dot(g, x, y, 13, 0xF2603E);
    stroke(g, x, y - 9, x, y + 9, 4, 0xFFD54A);
    stroke(g, x - 6, y + 11, x - 3, y + 19, 0.7f, 0x5A3B2A);
    stroke(g, x + 6, y + 11, x + 3, y + 19, 0.7f, 0x5A3B2A);
    roundBox(g, x - 4, y + 18, x + 4, y + 24, 1.5f, 0x8A5A3B);
  }
  y = v.far(33);  // the moon
  if (y > -30 && y < v.H + 30) {
    const float x = v.W * 0.2f;
    dot(g, x, y, 19, 0xF4EFD2);
    dot(g, x - 6, y - 5, 4.5f, 0xDDD5B0);
    dot(g, x + 7, y + 3, 3.2f, 0xDDD5B0);
    dot(g, x - 2, y + 9, 2.6f, 0xDDD5B0);
  }
  y = v.far(44);  // a satellite
  if (y > -20 && y < v.H + 20) {
    const float x = v.W - fmodf(ms / 60.0f, v.W + 60) + 30;
    roundBox(g, x - 17, y - 4, x - 6, y + 4, 1, 0x3D6BE0);
    roundBox(g, x + 6, y - 4, x + 17, y + 4, 1, 0x3D6BE0);
    roundBox(g, x - 5, y - 6, x + 5, y + 6, 2, 0xC9CBD6);
    stroke(g, x, y - 6, x, y - 11, 0.8f, 0xC9CBD6);
    dot(g, x, y - 12, 1.8f, ms / 500 % 2 ? C_RED : 0x5A1A18);
  }
  y = v.far(56);  // a planet with a ring
  if (y > -30 && y < v.H + 30) {
    const float x = v.W * 0.82f;
    dot(g, x, y, 14, 0xE8A35A);
    stroke(g, x - 11, y - 4, x + 9, y - 6, 1.4f, 0xF5C78B);
    stroke(g, x - 23, y + 6, x + 23, y - 6, 1.7f, 0xBFA7E8);
  }
  y = v.far(70);  // and a visitor
  if (y > -30 && y < v.H + 30) {
    const float x = v.W * 0.45f + sinf(ms % 4000 / 4000.0f * 6.2832f) * 14;
    BuddyLook look;
    look.ms = ms;
    drawBuddy(g, x, y + 2, 16, look);
    stroke(g, x - 15, y + 4, x + 15, y + 4, 4, 0x8FA3B8);
    for (int i = -1; i <= 1; i++) dot(g, x + i * 9, y + 5, 1.5f, ms / 250 % 3 == (uint32_t)(i + 1) ? 0x7DF9E0 : 0x3B4A58);
  }
}

// ---------------------------------------------------------------------------
// The building
// ---------------------------------------------------------------------------

// A little further round the colour circle with every floor.
uint32_t floorColor(int n) {
  static const uint32_t WHEEL[] = {0xFF7A6B, 0xFFB25C, 0xF7DB62, 0x86D977, 0x4FCFC0,
                                   0x5AA9F5, 0x8C86F2, 0xC87DEB, 0xF57FB8};
  static const int COUNT = sizeof(WHEEL) / sizeof(WHEEL[0]);
  const int step = (n + 15) % (COUNT * 3);
  return mix(WHEEL[step / 3], WHEEL[(step / 3 + 1) % COUNT], step % 3 / 3.0f);
}

// Windows are lit here and there, always the same ones. `boxOf` draws a box with the given
// edges and corners rounded by 1 or 2 pixels.
template <typename Number, typename Box>
void drawFloorWith(Number left, Number top, Number w, int tall, int n, Box boxOf) {
  if (w < 1) return;
  const uint32_t c = floorColor(n);
  const uint32_t dark = mix(c, C_BG, 0.45f);
  boxOf(left, top, left + w, top + tall, 2, mix(c, C_BG, 0.28f));
  boxOf(left, top, left + w, top + tall - 2, 2, c);
  boxOf(left + 1, top, left + w - 1, top + 2, 1, mix(c, C_TEXT, 0.45f));
  const int windows = ((int)w - 6) / 12;
  for (int i = 0; i < windows; i++) {
    const Number x = left + w / 2 + (i * 2 + 1 - windows) * 6;
    const bool lit = scramble(n * 37 + i) % 3 != 0;
    boxOf(x - 3, top + 4, x + 3, top + tall - 5, 1, lit ? 0xFFF0B8 : dark);
  }
}

void drawFloor(Gfx& g, float left, float top, float w, int tall, int n) {
  drawFloorWith(left, top, w, tall, n, [&](float l, float t, float r, float b, int round, uint32_t c) {
    roundBox(g, l, t, r, b, round, c);
  });
}

// Most floors have landed and sit still, so whole pixels will do.
void drawBuilding(Gfx& g, const View& v, const Tower& game) {
  for (int n = game.oldest(); n <= game.floors(); n++) {
    const int y = lroundf(v.top(n));
    if (y >= v.H) continue;
    const Floor& f = game.floor(n);
    const int left = lroundf(v.cx + f.x - f.w / 2);
    drawFloorWith(left, y, (int)lroundf(f.w), v.tall, n, [&](int l, int t, int r, int b, int round, uint32_t c) {
      box(g, l, t, r, b, round == 2 ? 7 : 12, c);
    });
  }
}

// ---------------------------------------------------------------------------
// Words
// ---------------------------------------------------------------------------

// With a dark edge all around, as there may be a cloud behind it.
void outlined(Gfx& g, const char* s, float x, float y, const lgfx::IFont* font, uint32_t color,
              textdatum_t datum) {
  static const int8_t AROUND[][2] = {{-1, 0}, {0, -1}, {1, 0}, {0, 1}, {1, 1}};
  for (const int8_t* by : AROUND) text(g, s, x + by[0], y + by[1], font, 0x10182A, datum);
  text(g, s, x, y, font, color, datum);
}

// A dark plate with words on it.
void drawPlate(Gfx& g, float cx, float y, const char* s) {
  const float w = widthOf(g, s, TINY) + 20;
  roundBox(g, cx - w / 2, y, cx + w / 2, y + 22, 11, 0x10121C);
  text(g, s, cx, y + 11, TINY, C_TEXT, textdatum_t::middle_center);
}

// What the agents are up to meanwhile: how many are running, in a ring as on their own
// screen, or a check when none is.
void drawAgents(Gfx& g, float right, float y, const Model& m) {
  const int total = totalRunning(m);
  int accounts = 0, ready = 0;
  for (const Provider& p : m.prov) {
    accounts += p.present && p.running;
    ready += p.present ? p.ready : 0;
  }
  if (!m.linkUp || (!total && !ready)) return;
  const float r = 10;
  const float x = right - r - 1;
  dot(g, x, y, r + 2.5f, 0x10121C);
  if (!total) {
    stroke(g, x - 5, y, x - 1.5f, y + 4, 1.4f, C_TEXT);
    stroke(g, x - 1.5f, y + 4, x + 5, y - 4, 1.4f, C_TEXT);
    return;
  }
  float at = (m.ms % 1600) * 360.0f / 1600.0f;
  for (const Provider& p : m.prov) {
    if (!p.present || !p.running) continue;
    arc(g, x, y, r, 2.4f, at, at + 230.0f / accounts, p.color);
    at += 360.0f / accounts;
  }
  char num[8];
  snprintf(num, sizeof(num), "%d", total);
  text(g, num, x + 0.5f, y, TINY, C_TEXT, textdatum_t::middle_center);
}

}  // namespace

void drawTower(Gfx& g, int W, int H, const Model& m) {
  using Phase = Tower::Phase;
  const Tower& game = m.tower;
  const bool landscape = W > H;
  const View v = viewOf(game, W, H);
  const uint32_t ms = game.clock();
  const Sky sky = skyAt(v.climb);
  gradient(g, sky.colors, 3);
  drawStars(g, v, sky, ms);
  drawSights(g, v, sky, ms);
  drawGround(g, v);
  drawBuilding(g, v, game);

  const Phase phase = game.phase();
  const float gap = landscape ? 12 : 22;             // between the building and the next floor
  const float hang = v.top(v.climb + 1) - gap;       // y of the top of that floor
  const float age = game.age();

  if (phase == Phase::Fall || phase == Phase::Over) {
    const Floor& f = game.falling();
    const float t = age / Tower::FALL_MS;
    float y = hang + gap * t * t;
    if (phase == Phase::Over) y = hang + gap * (1 + t) * (1 + t);  // past the building
    if (y < H) drawFloor(g, v.cx + f.x - f.w / 2, y, f.w, v.tall, game.floors() + 1);
  } else if (phase == Phase::Land) {
    const float t = age / 1000;
    const Floor& s = game.scrap();
    if (s.w > 0) {  // the broken-off piece tumbles down
      const float away = (s.x > game.floor(game.floors()).x ? 1 : -1) * 40 * t;
      drawFloor(g, v.cx + s.x + away - s.w / 2, v.top(game.floors()) + 500 * t * t, s.w, v.tall,
                game.floors());
    } else {  // a ring of light around a perfect one
      const Floor& f = game.floor(game.floors());
      const float grow = 7 * age / Tower::LAND_MS;
      const uint32_t glow = mix(C_TEXT, floorColor(game.floors()), age / Tower::LAND_MS);
      const float y = v.top(game.floors()) + v.tall / 2;
      for (int side = -1; side <= 1; side += 2) {
        const float x = v.cx + f.x + side * (f.w / 2 + 3 + grow);
        stroke(g, x, y - v.tall / 2 - grow / 2, x, y + v.tall / 2 + grow / 2, 1.2f, glow);
      }
    }
  }

  // The companion, with the next floor under its feet as soon as there is one.
  const Floor next = game.carried();
  const float bob = sinf(ms % 1100 / 1100.0f * 6.2832f) * 1.5f;
  const float deck = hang + bob;
  if (phase == Phase::Carry || phase == Phase::Title) {
    drawFloor(g, v.cx + next.x - next.w / 2, deck, next.w, v.tall, game.floors() + 1);
  } else if (phase == Phase::Land) {
    const float w = next.w * age / Tower::LAND_MS;
    drawFloor(g, v.cx + next.x - w / 2, deck, w, v.tall, game.floors() + 1);
  }
  // For a moment after a perfect one, even while the next is already on its way.
  const bool praise = game.row() > 0 && (phase == Phase::Land || (phase == Phase::Carry && age < 450));
  const bool cheering = phase == Phase::Over ? game.record() : praise;
  BuddyLook look = lookFor(m, cheering ? Mood::Happy : phase == Phase::Over ? Mood::Alert : Mood::Calm);
  look.hat = Hat::Propeller;
  look.ms = m.ms;
  look.gazing = true;
  look.gazeX = -next.x / Tower::REACH;
  look.gazeY = -0.8f;
  drawBuddy(g, v.cx + next.x, deck, LARGE_PANEL ? 42 : landscape ? 25 : 30, look);

  // Words.
  char line[24];
  if (phase == Phase::Title) {
    const float y = LARGE_PANEL ? 75 : landscape ? 38 : 66;
    outlined(g, "TOWER", W / 2, y, landscape || LARGE_PANEL ? BOLD24 : BOLD18, C_TEXT, textdatum_t::baseline_center);
    if (game.best()) {
      snprintf(line, sizeof(line), "best: %u floors", (unsigned)game.best());
      outlined(g, line, W / 2, y + 22, SMALL, C_TEXT, textdatum_t::baseline_center);
    }
    drawPlate(g, W / 2, LARGE_PANEL ? 125 : landscape ? 68 : H - 28, LARGE_PANEL ? "double-tap to play" : "press twice to play");
    drawAgents(g, W - 5, landscape ? 18 : 17, m);
    return;
  }
  drawAgents(g, W - 5, landscape ? 18 : 17, m);
  if (phase == Phase::Over && age > Tower::REST_MS) {
    if (game.record()) drawConfetti(g, W, 0, H, m.ms);
    const float w = 146, h = 108, x = (W - w) / 2, y = LARGE_PANEL ? (H - h) / 2 : landscape ? 32 : 104;
    roundBox(g, x, y, x + w, y + h, 14, 0x10121C);
    snprintf(line, sizeof(line), game.floors() == 1 ? "%d floor" : "%d floors", game.floors());
    text(g, line, W / 2, y + 34, BOLD18, C_TEXT, textdatum_t::baseline_center);
    if (game.record()) {
      text(g, "a new best!", W / 2, y + 57, BOLD, 0xFFD54A, textdatum_t::baseline_center);
    } else {
      snprintf(line, sizeof(line), "best: %u", (unsigned)game.best());
      text(g, line, W / 2, y + 57, SMALL, C_SUB, textdatum_t::baseline_center);
    }
    text(g, "press: once more", W / 2, y + 66, TINY, C_TEXT, textdatum_t::top_center);
    text(g, "hold: back", W / 2, y + 84, TINY, C_SUB, textdatum_t::top_center);
    return;
  }
  snprintf(line, sizeof(line), "%d", game.floors());
  outlined(g, line, 8, 32, BOLD18, C_TEXT, textdatum_t::baseline_left);
  if (praise) {
    if (game.row() > 1) {
      snprintf(line, sizeof(line), "perfect x%d", game.row());
    } else {
      snprintf(line, sizeof(line), "perfect");
    }
    outlined(g, line, 9, 51, BOLD, 0xFFE27A, textdatum_t::baseline_left);
  }
  if (game.paused()) drawPlate(g, W / 2, H - 28, "press to go on");
}
