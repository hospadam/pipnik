#include "planets.h"

#include <math.h>
#include <stdlib.h>

namespace {

struct Color {
  int r, g, b;
};

int clamp(int v) { return v < 0 ? 0 : v > 255 ? 255 : v; }
int larger(int a, int b) { return a > b ? a : b; }
int smaller(int a, int b) { return a < b ? a : b; }

Color unpack(uint32_t c) { return {(int)(c >> 16 & 0xFF), (int)(c >> 8 & 0xFF), (int)(c & 0xFF)}; }

// `part` is out of 256.
Color blend(Color a, Color b, int part) {
  return {a.r + ((b.r - a.r) * part >> 8), a.g + ((b.g - a.g) * part >> 8), a.b + ((b.b - a.b) * part >> 8)};
}

uint16_t* rowOf(Gfx& g, int y) { return (uint16_t*)g.getBuffer() + y * g.width(); }

// The frame keeps the two bytes of each pixel in the order the panel wants them.
uint16_t swapped(uint16_t c) { return (uint16_t)(c << 8 | c >> 8); }

Color read(uint16_t pixel) {
  const uint16_t c = swapped(pixel);
  return {c >> 11 << 3, (c >> 5 & 63) << 2, (c & 31) << 3};
}

// 16 bits per pixel cannot show enough shades for a ball, so neighbours differ a little.
uint16_t dithered(Color c, int x, int y) {
  static const uint8_t BAYER[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
  const int d = BAYER[y & 3][x & 3];
  const int r = clamp(c.r + (d >> 1)), green = clamp(c.g + (d >> 2)), b = clamp(c.b + (d >> 1));
  return swapped((uint16_t)(r >> 3 << 11 | green >> 2 << 5 | b >> 3));
}

// Smooth random hills, 0 to 255, about `cell` pixels apart.
int hills(int x, int y, int cell, uint32_t seed) {
  x += 1 << 14, y += 1 << 14;  // keep clear of negative numbers
  const int column = x / cell, row = y / cell;
  auto ease = [](int t) { return t * t * (768 - 2 * t) >> 16; };
  const int fx = ease((x - column * cell) * 256 / cell), fy = ease((y - row * cell) * 256 / cell);
  auto at = [&](int i, int j) { return (int)(scramble((uint32_t)(i * 7393 + j * 19349) ^ seed) & 0xFF); };
  const int above = at(column, row) * (256 - fx) + at(column + 1, row) * fx;
  const int below = at(column, row + 1) * (256 - fx) + at(column + 1, row + 1) * fx;
  return (int)(((int64_t)above * (256 - fy) + (int64_t)below * fy) >> 16);
}

// The colour at `x`, `y` from the middle, before light falls on it.

Color earth(int x, int y, int r) {
  const int land = hills(x, y, larger(3, r / 2), 1234), fine = hills(x, y, larger(2, r / 6), 4321);
  const int cloud = hills(x, y * 2, larger(3, r / 3), 999);
  Color c = land * 3 + fine > 560 ? Color{74 + fine / 6, 158 + fine / 8, 88} : Color{38, 104 + fine / 8, 206};
  if (cloud > 168) c = blend(c, {255, 255, 255}, smaller(255, (cloud - 168) * 5));
  return c;
}

Color moon(int x, int y, int r) {
  static const int8_t CRATERS[][3] = {{-30, -20, 22}, {25, -45, 14}, {15, 20, 26}, {-45, 35, 13},
                                      {50, 10, 12},   {-5, 60, 15},  {-10, -60, 9}};  // in hundredths of `r`
  Color c = {214, 212, 222};
  for (const int8_t* crater : CRATERS) {
    const int dx = x * 100 / r - crater[0], dy = y * 100 / r - crater[1];
    const int away = dx * dx + dy * dy, size = crater[2] * crater[2];
    if (away >= size) continue;
    const int light = away > size * 6 / 10 && dx + dy > 0 ? 112 : 80;  // its far wall catches the sun
    c = {c.r * light / 100, c.g * light / 100, c.b * light / 100};
  }
  const int rough = (hills(x, y, larger(3, r / 4), 5) - 128) / 9;
  return {c.r + rough, c.g + rough, c.b + rough};
}

Color mars(int x, int y, int r) {
  const int broad = hills(x, y, larger(3, r / 2), 77), fine = hills(x, y, larger(2, r / 5), 9);
  if (y < -r * 82 / 100 + (fine >> 6)) return {244, 236, 232};  // ice
  const int dark = (broad * 2 + fine) / 3;
  return {236 - dark * 90 / 255, 122 - dark * 74 / 255, 74 - dark * 46 / 255};
}

Color jupiter(int x, int y, int r) {
  static const uint32_t BELTS[] = {0xC9A27E, 0xE9D2B0, 0xB9835C, 0xF1DFC4, 0xD9A878, 0xA96F4E,
                                   0xEBD5B4, 0xC4936A, 0xF0DDBF, 0xB98B68, 0xDDBE98, 0xC09A7A};
  const int sx = x - r * 30 / 100, sy = y - r * 28 / 100;
  if (sx * sx * 5 + sy * sy * 14 < r * r / 3) return {206, 92, 62};  // the red spot
  const int wave = (hills(x * 2, y * 3, larger(3, r / 3), 31) - 128) / 14;
  return unpack(BELTS[larger(0, ((y + r) * 100 / r + wave) / 18) % 12]);
}

Color saturn(int x, int y, int r) {
  static const uint32_t BELTS[] = {0xE8D3A0, 0xF3E2B8, 0xDCC18A, 0xEFDCAE};
  return unpack(BELTS[((y * 16 + x * 4) / r + 40) / 5 & 3]);
}

// One half of Saturn's ring: what is behind the planet, or in front of it.
void ring(Gfx& g, int cx, int cy, int r, bool front) {
  const int wide = r * 21 / 10, tall = r * 6 / 10;  // before it is tilted...
  static const int COS = 63, SIN = -17;             // ...by this much, in 64ths
  for (int y = larger(0, cy - r * 11 / 10); y <= smaller(g.height() - 1, cy + r * 11 / 10); y++) {
    for (int x = larger(0, cx - wide); x <= smaller(g.width() - 1, cx + wide); x++) {
      const int dx = x - cx, dy = y - cy;
      const int u = dx * COS + dy * SIN, v = dy * COS - dx * SIN;
      if ((v > 0) != front) continue;
      // 1024 at its outer edge.
      const int out = (int)((int64_t)u * u / (4 * wide * wide) + (int64_t)v * v / (4 * tall * tall));
      if (out > 1024 || out < 430 || (out > 760 && out < 800)) continue;
      const int k = out < 760 ? 210 - (760 - out) / 6 : 165;
      rowOf(g, y)[x] = dithered({k, k * 88 / 100, k * 66 / 100}, x, y);
    }
  }
}

}  // namespace

void drawPlanet(Gfx& g, int cx, int cy, int r, Planet kind) {
  static Color (*const SURFACE[])(int, int, int) = {earth, moon, mars, jupiter, saturn};
  if (kind == Planet::Saturn) ring(g, cx, cy, r, false);
  const int sunX = -r * 45 / 100, sunY = sunX;  // where it is brightest
  for (int y = larger(-r, -cy); y <= smaller(r, g.height() - 1 - cy); y++) {
    uint16_t* const row = rowOf(g, cy + y);
    const float half = sqrtf((float)(r * r - y * y) + 0.25f);
    for (int x = larger((int)-ceilf(half), -cx); x <= smaller((int)ceilf(half), g.width() - 1 - cx); x++) {
      const float inside = half - abs(x);
      if (inside <= 0) continue;
      const int far = ((x - sunX) * (x - sunX) + (y - sunY) * (y - sunY)) * 256 / (r * r * 27 / 10);
      const int light = larger(26, 276 - far);
      Color c = SURFACE[(int)kind](x, y, r);
      c = {clamp(c.r * light >> 8), clamp(c.g * light >> 8), clamp(c.b * light >> 8)};
      if (inside < 1) c = blend(read(row[cx + x]), c, (int)(inside * 256));
      row[cx + x] = dithered(c, cx + x, cy + y);
    }
  }
  if (kind == Planet::Saturn) ring(g, cx, cy, r, true);
}
