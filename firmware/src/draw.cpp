#include "draw.h"

#include <math.h>
#include <stdlib.h>

#include <cstddef>
#include <type_traits>

namespace {

// Everything here is in sixteenths of a pixel, with the middle of a pixel at its whole
// number. A shape is described by how far a point is outside it, or inside if negative; a
// pixel within half a pixel of the edge is covered in part.
constexpr int ONE = 16;
constexpr int HALF = ONE / 2;

int fixed(float v) { return (int)lroundf(v * ONE); }
int larger(int a, int b) { return a > b ? a : b; }
int smaller(int a, int b) { return a < b ? a : b; }

int squareRoot(uint32_t n) {
  uint32_t root = 0;
  uint32_t bit = 1u << 30;
  while (bit > n) bit >>= 2;
  for (; bit; bit >>= 2) {
    if (n >= root + bit) {
      n -= root + bit;
      root = (root >> 1) + bit;
    } else {
      root >>= 1;
    }
  }
  return (int)root;
}

// Distance outside a circle of radius `r` around the origin. It is exact near the edge;
// further off, where only the order of size matters, it saves the square root by
// understating how far off.
int outsideCircle(int x, int y, int r) {
  x = abs(x);
  y = abs(y);
  const int square = x * x + y * y;
  const int in = r - HALF;
  const int out = r + HALF;
  if (square >= out * out) return larger(HALF, larger(larger(x, y), (x + y) * 181 / 256) - r);
  if (in > 0 && square <= in * in) return -larger(HALF, r - larger(x, y) - smaller(x, y) / 2);
  if (r < 4 * ONE) return squareRoot(square) - r;
  // This close to a circle this large, two divisions come to the same and are quicker.
  const int more = square - r * r;
  return more / (2 * r + more / (2 * r));
}

// The frame keeps the two bytes of each pixel in the order the panel wants them.
uint16_t swapped(uint16_t c) { return (uint16_t)(c << 8 | c >> 8); }

// Mixes `part` sixteenths of one colour into another. With green moved out of the way,
// all three components fit in one multiplication.
uint16_t blend(uint16_t under, uint16_t over, int part) {
  static const uint32_t SPREAD = 0x07E0F81F;
  const uint32_t a = (under | (uint32_t)under << 16) & SPREAD;
  const uint32_t b = (over | (uint32_t)over << 16) & SPREAD;
  const uint32_t mixed = ((a * (ONE - part) + b * part) >> 4) & SPREAD;
  return (uint16_t)(mixed | mixed >> 16);
}

// Two neighbouring pixels, which take no longer to write than one.
typedef uint32_t __attribute__((may_alias)) Pair;

// Sets the pixels of a row from `x` up to but not including `end`.
void run(uint16_t* row, int x, int end, uint16_t c) {
  if (x < end && ((uintptr_t)(row + x) & 2)) row[x++] = c;
  Pair* out = (Pair*)(row + x);
  const uint32_t both = c | (uint32_t)c << 16;
  for (; x + 1 < end; x += 2) *out++ = both;
  if (x < end) row[x] = c;
}

// Fills the part of a shape that lies in the given columns and rows of pixels. `outside`
// describes the shape. It writes to the frame's memory itself, as blending one pixel through
// the library takes longer than all the rest. From any point, nothing changes until at least
// as far on as the edge is away, so it skips ahead by that much. What is fully inside has to
// be a single run in every row, as it is in all convex shapes, so that only its two ends have
// to be looked for. `within` can leave out pixels one by one.
template <typename Outside, typename Within>
void fillPart(Gfx& g, int left, int top, int right, int bottom, uint32_t color, Outside outside,
              Within within) {
  int32_t clipX, clipY, clipW, clipH;
  g.getClipRect(&clipX, &clipY, &clipW, &clipH);
  const int x0 = larger(left, clipX), x1 = smaller(right, clipX + clipW - 1);
  const int y0 = larger(top, clipY), y1 = smaller(bottom, clipY + clipH - 1);
  const uint16_t c = rgb(color);
  const uint16_t solid = swapped(c);
  constexpr bool ALL = std::is_same<Within, std::nullptr_t>::value;
  for (int y = y0; y <= y1; y++) {
    uint16_t* const row = (uint16_t*)g.getBuffer() + y * g.width();
    auto wanted = [&](int x) {
      if constexpr (ALL) return true;
      else return within(x * ONE, y * ONE);
    };
    auto cover = [&](int x, int d) {
      if (wanted(x)) row[x] = swapped(blend(swapped(row[x]), c, HALF - d));
    };
    int x = x0;
    int end = x1 + 1;
    while (x < end) {
      const int d = outside(x * ONE, y * ONE);
      if (d <= -HALF) break;
      if (d < HALF) cover(x++, d);
      else x += 1 + (d - HALF) / ONE;
    }
    // Here the run starts at `x`, if there is one.
    while (end - 1 > x) {
      const int last = end - 1;
      const int d = outside(last * ONE, y * ONE);
      if (d <= -HALF) break;
      if (d < HALF) cover(last, d);
      end = larger(x + 1, d < HALF ? last : last - (d - HALF) / ONE);
    }
    if constexpr (ALL) {
      run(row, x, end, solid);
    } else {
      for (; x < end; x++) {
        if (wanted(x)) row[x] = solid;
      }
    }
  }
}

// The same for a whole convex shape within the given edges.
template <typename Outside, typename Within = std::nullptr_t>
void fill(Gfx& g, int left, int top, int right, int bottom, uint32_t color, Outside outside,
          Within within = nullptr) {
  fillPart(g, (left - HALF) >> 4, (top - HALF) >> 4, (right + HALF) >> 4, (bottom + HALF) >> 4, color,
           outside, within);
}

}  // namespace

void gradient(Gfx& g, const uint32_t* colors, int count, int rows) {
  // How much of a step in brightness to add before rounding down, in eighths.
  static const uint8_t DITHER[2][2] = {{1, 5}, {7, 3}};
  const int W = g.width(), H = rows ? rows : g.height();
  for (int y = 0; y < H; y++) {
    const int at = y * (count - 1) * 256 / H;  // the whole number is the colour above
    const uint32_t above = colors[at >> 8], below = colors[(at >> 8) + 1];
    const int part = at & 0xFF;
    uint32_t both = 0;
    for (int x = 0; x < 2; x++) {
      const int extra = DITHER[y & 1][x] << 8;
      // Red, green and blue, with 8 more bits than they had.
      auto component = [=](int shift) {
        return (int)((above >> shift & 0xFF) * (256 - part) + (below >> shift & 0xFF) * part);
      };
      const int r = smaller(0xFFFF, component(16) + extra) >> 11;
      const int green = smaller(0xFFFF, component(8) + extra / 2) >> 10;
      const int b = smaller(0xFFFF, component(0) + extra) >> 11;
      both |= (uint32_t)swapped((uint16_t)(r << 11 | green << 5 | b)) << (16 * x);
    }
    Pair* out = (Pair*)((uint16_t*)g.getBuffer() + y * W);
    for (Pair* const end = out + W / 2; out < end;) *out++ = both;
  }
}

void glow(Gfx& g, int cx, int cy, int radius, uint32_t color, float strength) {
  static const uint8_t BAYER[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
  int32_t clipX, clipY, clipW, clipH;
  g.getClipRect(&clipX, &clipY, &clipW, &clipH);
  int light[3];
  for (int i = 0; i < 3; i++) light[i] = smaller(255, (int)((color >> (16 - 8 * i) & 0xFF) * strength));
  for (int y = larger(clipY, cy - radius); y < smaller(clipY + clipH, cy + radius + 1); y++) {
    uint16_t* const row = (uint16_t*)g.getBuffer() + y * g.width();
    for (int x = larger(clipX, cx - radius); x < smaller(clipX + clipW, cx + radius + 1); x++) {
      const int near = radius * radius - (x - cx) * (x - cx) - (y - cy) * (y - cy);
      if (near <= 0) continue;
      const int part = near * 256 / (radius * radius), bright = part * part >> 8;
      const int extra = BAYER[y & 3][x & 3];
      const uint16_t c = swapped(row[x]);
      const int r = smaller(31, (c >> 11) + ((light[0] * bright + (extra << 7)) >> 11));
      const int green = smaller(63, (c >> 5 & 63) + ((light[1] * bright + (extra << 6)) >> 10));
      const int b = smaller(31, (c & 31) + ((light[2] * bright + (extra << 7)) >> 11));
      row[x] = swapped((uint16_t)(r << 11 | green << 5 | b));
    }
  }
}

void stroke(Gfx& g, float ax, float ay, float bx, float by, float radius, uint32_t color) {
  const int x0 = fixed(ax), y0 = fixed(ay);
  const int dx = fixed(bx) - x0, dy = fixed(by) - y0;
  const int r = fixed(radius);
  const int square = dx * dx + dy * dy;
  const int length = (int)lroundf(sqrtf((float)square));
  fill(g, x0 + smaller(dx, 0) - r, y0 + smaller(dy, 0) - r, x0 + larger(dx, 0) + r,
       y0 + larger(dy, 0) + r, color, [=](int x, int y) {
         x -= x0;
         y -= y0;
         const int along = x * dx + y * dy;
         if (along <= 0) return outsideCircle(x, y, r);
         if (along >= square) return outsideCircle(x - dx, y - dy, r);
         return abs(x * dy - y * dx) / length - r;
       });
}

void roundBox(Gfx& g, float left, float top, float right, float bottom, float radius,
              uint32_t color) {
  const int x0 = fixed(left), y0 = fixed(top), x1 = fixed(right), y1 = fixed(bottom);
  const int r = smaller(fixed(radius), smaller(x1 - x0, y1 - y0) / 2);
  const int cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
  // Half the size of the part whose edge the corners' circles are centred on.
  const int w = (x1 - x0) / 2 - r, h = (y1 - y0) / 2 - r;
  fill(g, x0, y0, x1, y1, color, [=](int x, int y) {
    x = abs(x - cx) - w;
    y = abs(y - cy) - h;
    return x > 0 && y > 0 ? outsideCircle(x, y, r) : larger(x, y) - r;
  });
}

void box(Gfx& g, int left, int top, int right, int bottom, int corner, uint32_t color) {
  int32_t clipX, clipY, clipW, clipH;
  g.getClipRect(&clipX, &clipY, &clipW, &clipH);
  const uint16_t c = rgb(color);
  const uint16_t solid = swapped(c);
  for (int y = larger(top, clipY); y < smaller(bottom, clipY + clipH); y++) {
    uint16_t* const row = (uint16_t*)g.getBuffer() + y * g.width();
    const bool edge = y == top || y == bottom - 1;
    run(row, larger(left + edge, clipX), smaller(right - edge, clipX + clipW), solid);
    if (!edge) continue;
    for (int x : {left, right - 1}) {
      if (x < clipX || x >= clipX + clipW) continue;
      row[x] = swapped(blend(swapped(row[x]), c, corner));
    }
  }
}

void triangle(Gfx& g, float ax, float ay, float bx, float by, float cx, float cy, uint32_t color) {
  int xs[] = {fixed(ax), fixed(bx), fixed(cx)};
  int ys[] = {fixed(ay), fixed(by), fixed(cy)};
  // Go round it clockwise, so that outside is on the left of every side.
  if ((xs[1] - xs[0]) * (ys[2] - ys[0]) < (xs[2] - xs[0]) * (ys[1] - ys[0])) {
    const int x = xs[1], y = ys[1];
    xs[1] = xs[2], ys[1] = ys[2];
    xs[2] = x, ys[2] = y;
  }
  struct Side {
    int x, y, dx, dy, length;
  } sides[3];
  int left = xs[0], right = xs[0], top = ys[0], bottom = ys[0];
  for (int i = 0; i < 3; i++) {
    const int dx = xs[(i + 1) % 3] - xs[i], dy = ys[(i + 1) % 3] - ys[i];
    sides[i] = {xs[i], ys[i], dx, dy, larger(1, (int)lroundf(sqrtf((float)(dx * dx + dy * dy))))};
    left = smaller(left, xs[i]), right = larger(right, xs[i]);
    top = smaller(top, ys[i]), bottom = larger(bottom, ys[i]);
  }
  fill(g, left, top, right, bottom, color, [&](int x, int y) {
    int most = -0x7FFFFFFF;
    for (const Side& s : sides) {
      most = larger(most, ((x - s.x) * s.dy - (y - s.y) * s.dx) / s.length);
    }
    return most;
  });
}

void arc(Gfx& g, float cx, float cy, float radius, float thick, float from, float to,
         uint32_t color) {
  static const float RADIANS = 0.017453293f;
  const int x0 = fixed(cx), y0 = fixed(cy);
  const int mid = fixed(radius), half = fixed(thick / 2);
  const int reach = mid + half + HALF;
  auto outsideRing = [=](int x, int y) {
    x -= x0;
    y -= y0;
    return larger(outsideCircle(x, y, mid + half), -outsideCircle(x, y, mid - half));
  };
  // A ring has two runs in most rows, but only one on either side of its middle.
  auto ring = [&](auto within) {
    const int top = (y0 - reach) >> 4, bottom = (y0 + reach) >> 4, middle = x0 >> 4;
    fillPart(g, (x0 - reach) >> 4, top, middle, bottom, color, outsideRing, within);
    fillPart(g, middle + 1, top, (x0 + reach) >> 4, bottom, color, outsideRing, within);
  };
  if (to - from >= 360) return ring(nullptr);

  // The middles of its ends, as seen from the centre.
  const int ax = fixed(radius * cosf(from * RADIANS)), ay = fixed(radius * sinf(from * RADIANS));
  const int bx = fixed(radius * cosf(to * RADIANS)), by = fixed(radius * sinf(to * RADIANS));
  const bool wide = to - from > 180;
  auto between = [=](int x, int y) {
    x -= x0;
    y -= y0;
    const bool afterStart = ax * y - ay * x >= 0;
    const bool beforeEnd = x * by - y * bx >= 0;
    return wide ? afterStart || beforeEnd : afterStart && beforeEnd;
  };
  ring(between);
  auto end = [&](int x1, int y1) {  // half a disc
    fill(g, x1 - half, y1 - half, x1 + half, y1 + half, color,
         [=](int x, int y) { return outsideCircle(x - x1, y - y1, half); },
         [=](int x, int y) { return !between(x, y); });
  };
  end(x0 + ax, y0 + ay);
  end(x0 + bx, y0 + by);
}

// ---------------------------------------------------------------------------
// Text
// ---------------------------------------------------------------------------

// The proportional fonts, or null for the small one, which is left to the library.
static const lgfx::GFXfont* proportional(const lgfx::IFont* font) {
  return font->getType() == lgfx::IFont::font_type_t::ft_gfx ? (const lgfx::GFXfont*)font : nullptr;
}

static const lgfx::GFXglyph& letterOf(const lgfx::GFXfont& font, char c) {
  const uint8_t code = (uint8_t)c;
  return font.glyph[(code < font.first || code > font.last ? ' ' : code) - font.first];
}

int widthOf(Gfx& g, const char* s, const lgfx::IFont* font) {
  const lgfx::GFXfont* f = proportional(font);
  if (!f) {
    g.setFont(font);
    return g.textWidth(s);
  }
  int x = 0;
  int end = 0;
  for (; *s; s++) {
    const lgfx::GFXglyph& letter = letterOf(*f, *s);
    if (!x && !end && letter.xOffset < 0) x = -letter.xOffset;
    end = x + larger(letter.xAdvance, letter.width + letter.xOffset);
    x += letter.xAdvance;
  }
  return end;
}

void text(Gfx& g, const char* s, int x, int y, const lgfx::IFont* font, uint32_t color,
          textdatum_t datum) {
  const lgfx::GFXfont* f = proportional(font);
  if (!f) {
    g.setFont(font);
    g.setTextDatum(datum);
    g.setTextColor(rgb(color));
    g.drawString(s, x, y);
    return;
  }
  if (!*s) return;
  if (datum & textdatum_t::top_center) {
    x -= widthOf(g, s, font) >> 1;
  } else if (datum & textdatum_t::top_right) {
    x -= widthOf(g, s, font);
  }
  if (!(datum & textdatum_t::baseline_left)) {  // `y` becomes the baseline
    lgfx::FontMetrics metrics;
    font->getDefaultMetric(&metrics);
    if (datum & textdatum_t::middle_left) y -= metrics.height >> 1;
    if (datum & textdatum_t::bottom_left) y -= metrics.height;
    y += metrics.baseline;
  }
  int32_t clipX, clipY, clipW, clipH;
  g.getClipRect(&clipX, &clipY, &clipW, &clipH);
  const uint16_t c = swapped(rgb(color));
  const int first = letterOf(*f, *s).xOffset;
  if (first < 0) x -= first;
  for (; *s; s++) {
    const lgfx::GFXglyph& letter = letterOf(*f, *s);
    const int left = x + letter.xOffset;
    x += letter.xAdvance;
    if (left >= clipX + clipW || left + letter.width <= clipX) continue;
    // One bit per pixel, row after row without gaps.
    const uint8_t* data = f->bitmap + letter.bitmapOffset;
    uint8_t bits = 0;
    int n = 0;
    for (int row = y + letter.yOffset, end = row + letter.height; row < end; row++) {
      const bool visible = row >= clipY && row < clipY + clipH;
      uint16_t* const out = (uint16_t*)g.getBuffer() + row * g.width();
      for (int px = left; px < left + letter.width; px++, n++, bits <<= 1) {
        if (!(n & 7)) bits = *data++;
        if ((bits & 0x80) && visible && px >= clipX && px < clipX + clipW) out[px] = c;
      }
    }
  }
}
