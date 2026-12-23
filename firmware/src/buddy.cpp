#include "buddy.h"

#include <math.h>

namespace {

struct Coat {
  const char* name;
  uint32_t fur;
  uint32_t shade;  // parts further back: tail and body
  uint32_t ear;    // the inside
};
// In the order of host/badges.py.
const Coat COATS[] = {
    {"cloud", 0xECE8F8, 0xBDB4DA, C_BUDDY},
    {"ginger", 0xFFB562, 0xD8843A, 0xFFE3C2},
    {"midnight", 0x5A5F96, 0x3E4270, 0xA7ABF0},
    {"mint", 0xB6F2D2, 0x7CC9A2, 0x3FB6A8},
    {"rose", 0xFFBCD2, 0xE28CAC, 0xFF6B9A},
    {"gold", 0xFFDC5E, 0xD6A026, 0xFFF3BF},
};
const Coat& coatNumbered(uint8_t n) { return COATS[n < sizeof(COATS) / sizeof(COATS[0]) ? n : 0]; }
constexpr uint32_t VISOR = 0x14141C;
constexpr uint32_t EYE = 0x7DF9E0;
constexpr uint32_t EYE_ALERT = 0xFFFFFF;
constexpr uint32_t EYE_TIRED = 0xFFC45E;
constexpr uint32_t EYE_ASLEEP = 0x8C86B8;
constexpr uint32_t GOLD = 0xFFD54A;
constexpr uint32_t ROSE = 0xFF6B9A;

// Draws in the companion's own units: its head is 48 wide, x runs right from its middle,
// and y runs up from the floor.
struct Pen {
  Gfx& g;
  float ox, oy, k;
  const Coat& coat;

  float px(float x) const { return ox + x * k; }
  float py(float y) const { return oy - y * k; }
  Pen moved(float dx, float dy) const { return Pen{g, ox + dx * k, oy - dy * k, k, coat}; }

  // `x` is the middle and `y` the bottom edge.
  void box(float x, float y, float w, float h, float r, uint32_t c) const {
    roundBox(g, px(x - w / 2), py(y + h), px(x + w / 2), py(y), r * k, c);
  }
  void line(float x0, float y0, float x1, float y1, float r, uint32_t c) const {
    stroke(g, px(x0), py(y0), px(x1), py(y1), r * k, c);
  }
  void dot(float x, float y, float r, uint32_t c) const { line(x, y, x, y, r, c); }
  void tri(float x0, float y0, float x1, float y1, float x2, float y2, uint32_t c) const {
    triangle(g, px(x0), py(y0), px(x1), py(y1), px(x2), py(y2), c);
  }
  void band(float x, float y, float outer, float inner, float from, float to, uint32_t c) const {
    arc(g, px(x), py(y), (outer + inner) / 2 * k, (outer - inner) * k, from, to, c);
  }
};

// Swings between -1 and 1 once every `period` milliseconds.
float swing(uint32_t ms, uint32_t period) {
  return sinf((float)(ms % period) * 6.2831853f / (float)period);
}

bool blinking(uint32_t ms) {
  const uint32_t t = ms % 4300;
  const bool twice = scramble(ms / 4300) % 3 == 0;
  return t < 130 || (twice && t > 280 && t < 400);
}

// Which way it is looking, -1 to 1; mostly straight ahead.
float glance(uint32_t ms) {
  static const float WAYS[] = {0, 0, -1, 0, 1, 0};
  return WAYS[scramble(ms / 1900) % 6];
}

// A firefly loops around the companion's head.
struct Spot {
  float x, y;
};
Spot fireflyAt(float t) { return {34 * sinf(t * 12.6f), 46 + 11 * sinf(t * 18.9f)}; }

void drawFirefly(const Pen& p, const BuddyLook& look) {
  const Spot at = fireflyAt(look.firefly);
  // It fades in and out, and flickers.
  const float near = sinf(look.firefly * 3.1416f) * 4;
  const float glow = (near > 1 ? 1 : near) * (look.ms / 90 % 5 ? 1 : 0.7f);
  p.dot(at.x, at.y, 2.8f * glow, 0xFFE27A);
}

void drawEyes(const Pen& p, const BuddyLook& look) {
  const uint32_t ms = look.ms;
  const float apart = 8.5f;
  const float mid = 29.5f;
  switch (look.mood) {
    case Mood::Happy:
      for (int side = -1; side <= 1; side += 2) {
        p.band(side * apart, mid - 3, 6, 3.4f, 180, 360, EYE);
      }
      return;
    case Mood::Asleep:
      for (int side = -1; side <= 1; side += 2) {
        p.band(side * apart, mid + 2, 5, 3.4f, 0, 180, EYE_ASLEEP);
      }
      return;
    case Mood::Tired: {
      const float dx = glance(ms) * 1.5f;
      for (int side = -1; side <= 1; side += 2) {
        p.box(side * apart + dx, mid - 5, 8, blinking(ms) ? 1.5f : 5, 2, EYE_TIRED);
      }
      return;
    }
    case Mood::Alert:
      for (int side = -1; side <= 1; side += 2) {
        if (blinking(ms)) {
          p.box(side * apart, mid - 1, 9, 2, 1, EYE_ALERT);
        } else {
          p.box(side * apart, mid - 7, 9.5f, 14, 4.7f, EYE_ALERT);
        }
      }
      return;
    default:
      break;
  }
  float dx = glance(ms) * 3;
  float dy = 0;
  if (look.mood == Mood::Walk) dx = look.facing * 4.0f;
  if (look.firefly >= 0) {
    const Spot at = fireflyAt(look.firefly);
    dx = at.x / 8;
    dy = (at.y - 42) / 6;
  }
  if (look.gazing) {
    dx = look.gazeX * 4;
    dy = look.gazeY * 4;
  }
  if (look.mood == Mood::Work) {
    // Reads along a line of code, jumps back, and looks up now and then.
    const uint32_t t = ms % 900;
    dx = -3.5f + 7.0f * t / 900;
    dy = scramble(ms / 2700) % 4 == 0 ? 1 : -2;
  }
  for (int side = -1; side <= 1; side += 2) {
    if (blinking(ms)) {
      p.box(side * apart + dx, mid - 1 + dy, 7, 2, 1, EYE);
    } else {
      p.box(side * apart + dx, mid - 5.5f + dy, 7, 11, 3.5f, EYE);
    }
  }
}

void drawEars(const Pen& p, float droop) {
  for (int s = -1; s <= 1; s += 2) {
    const float tipX = s * (19 + droop * 5);
    const float tipY = 57 - droop * 8;
    p.tri(s * 23, 36, tipX, tipY, s * 5, 46, p.coat.fur);
    p.dot(tipX - s * 0.6f, tipY - 1.6f, 1.6f, p.coat.fur);  // takes the edge off the point
    p.tri(s * 19.5f, 41, tipX - s * 0.8f, tipY - 5, s * 10.5f, 46, p.coat.ear);
  }
}

// Worn on the head, whose top edge is at 47 between the ears.
void drawHat(const Pen& p, Hat hat, uint32_t ms) {
  switch (hat) {
    case Hat::None:
      break;
    case Hat::Bow:
      p.tri(13, 47, 3, 53, 3, 41, ROSE);
      p.tri(13, 47, 23, 53, 23, 41, ROSE);
      p.dot(13, 47, 3, 0xD9467A);
      break;
    case Hat::Headphones:
      p.band(0, 30, 27, 23.5f, 195, 345, 0x6C7BFF);
      p.box(-25, 21, 8, 18, 4, 0x4C5BE0);
      p.box(25, 21, 8, 18, 4, 0x4C5BE0);
      break;
    case Hat::Beanie:
      // Half a disc: the brim covers where it is cut off.
      p.g.setClipRect(0, 0, p.g.width(), (int)p.py(44));
      p.dot(0, 45, 14, 0x3FB6A8);
      p.g.clearClipRect();
      p.box(0, 43, 32, 5, 2.5f, 0x2C8C81);
      p.dot(0, 60, 3.4f, C_TEXT);
      break;
    case Hat::Wizard:
      p.tri(-14, 46, 14, 46, 5, 75, 0x6A4BD8);
      p.box(0, 43.5f, 38, 5, 2.5f, 0x5237B5);
      p.dot(1, 54, 1.7f, GOLD);
      p.dot(5, 63, 1.2f, GOLD);
      break;
    case Hat::Crown:
      p.tri(-14, 47, -14, 60, -4, 47, GOLD);
      p.tri(-8, 47, 0, 62, 8, 47, GOLD);
      p.tri(14, 47, 14, 60, 4, 47, GOLD);
      p.box(0, 45, 29, 6, 1, 0xF2B91D);
      p.dot(0, 48, 1.8f, ROSE);
      break;
    case Hat::Santa: {
      const float flop = swing(ms, 2600) * 1.2f;
      // Cone, then the tip folding over to one side, then the trim with a line under it to
      // tell its white from the fur.
      p.tri(-18, 48, 18, 48, 2, 70, 0xE0393E);
      p.line(3, 67, 15, 64, 3.6f, 0xE0393E);
      p.line(15, 64, 23 + flop, 57, 2.8f, 0xC42D33);
      p.dot(24 + flop, 54, 4.4f, C_TEXT);
      p.box(0, 41.5f, 41, 8, 4, p.coat.shade);
      p.box(0, 43, 41, 7.5f, 3.7f, C_TEXT);
      break;
    }
    case Hat::Party:
      p.tri(-11, 46, 11, 46, 0, 70, 0xFF6B9A);
      p.line(-7, 51, 6, 57, 1.1f, GOLD);
      p.line(-3, 59, 3, 62, 1.1f, GOLD);
      p.dot(0, 70, 3.4f, GOLD);
      break;
    case Hat::Propeller: {
      p.g.setClipRect(0, 0, p.g.width(), (int)p.py(44));
      p.dot(0, 45, 14, 0xE0393E);
      p.g.clearClipRect();
      p.tri(-5, 45, 5, 45, 0, 59, GOLD);
      p.box(0, 43, 32, 4.5f, 2.2f, 0x3D6BE0);
      p.line(0, 59, 0, 65, 1.1f, C_SUB);
      // Seen from the side, the blades grow and shrink as they turn.
      const float blade = 4 + 12 * fabsf(cosf(ms * 0.021f));
      p.line(-blade, 65.5f, blade, 65.5f, 1.7f, C_TEXT);
      p.dot(0, 65.5f, 2.2f, GOLD);
      break;
    }
  }
}

void drawHead(const Pen& p, const BuddyLook& look, float droop) {
  drawEars(p, droop);
  p.box(0, 13, 48, 34, 14, p.coat.fur);
  p.box(0, 18, 39, 23, 10, VISOR);
  drawEyes(p, look);
  drawHat(p, look.hat, look.ms);
}

void drawTail(const Pen& p, uint32_t ms, uint32_t period, int side) {
  const float sway = swing(ms, period) * 3.5f;
  p.line(side * 12, 5, side * 22, 7, 2.6f, p.coat.shade);
  p.line(side * 22, 7, side * (26 + sway * 0.6f), 18 + fabsf(sway) * 0.3f, 2.6f, p.coat.shade);
}

void drawFeet(const Pen& p, float left, float right) {
  p.box(-8.5f, left, 12, 6, 3, p.coat.fur);
  p.box(8.5f, right, 12, 6, 3, p.coat.fur);
}

void drawSleeping(const Pen& p, const BuddyLook& look) {
  const float breath = swing(look.ms, 4200);
  // Curled up: the back rises behind the head, and the tail comes round in front.
  p.box(12, 0, 44, 25 + breath * 1.2f, 13, p.coat.shade);
  const Pen head = p.moved(-7, -12.5f + breath * 0.5f);
  drawHead(head, look, 0.6f);
  p.line(32, 3, 12, 2.5f, 2.8f, p.coat.shade);
}

// Even at work there is time for a sip of coffee now and then, or an idea.
enum class Pause { None, Sip, Idea };

// `t` is how far along that is, from 0 to 1.
Pause pauseAt(uint32_t ms, float* t) {
  static const uint32_t SPELL = 15000, FROM = 6000, LASTS = 3200;
  const uint32_t luck = scramble(ms / SPELL + 11) % 5;
  const uint32_t at = ms % SPELL;
  if (luck > 1 || at < FROM || at >= FROM + LASTS) return Pause::None;
  *t = (at - FROM) / (float)LASTS;
  return luck ? Pause::Sip : Pause::Idea;
}

void drawBulb(const Pen& p, float t, uint32_t ms) {
  const float x = -27, y = 50;
  const float size = t < 0.1f ? t * 13 : t < 0.16f ? 1.3f - (t - 0.1f) * 5 : t > 0.94f ? (1 - t) * 16 : 1;
  p.box(x, y - 8.5f * size, 5 * size, 5 * size, 1.2f * size, C_SUB);
  p.dot(x, y, 5.2f * size, 0xFFD94F);
  if (size < 1 || ms / 220 % 2) return;
  for (int i = 0; i < 5; i++) {
    const float a = 0.785f * i;
    p.line(x + cosf(a) * 7.8f, y + sinf(a) * 7.8f, x + cosf(a) * 10, y + sinf(a) * 10, 0.8f, 0xFFD94F);
  }
}

void drawWorking(const Pen& p, const BuddyLook& look) {
  const uint32_t ms = look.ms;
  float t = 0;
  const Pause pause = pauseAt(ms, &t);
  const bool sipping = pause == Pause::Sip;
  const bool struck = pause == Pause::Idea && t < 0.55f;  // then it cannot type fast enough
  // The more there is to keep up with, the faster it types and the more comes of it.
  const int agents = look.agents < 5 ? look.agents : 5;
  const uint32_t stroke = pause == Pause::Idea || agents >= 4 ? 80 : agents >= 2 ? 120 : 160;

  // Bits of finished work float up from either side of the screen.
  const int bits = pause == Pause::Idea ? 0 : 2 + agents;
  for (int i = 0; i < bits; i++) {
    const uint32_t at = ms + i * 1640 / bits;
    const float up = (at % 1640) / 1640.0f;
    const float x = (i % 2 ? 1 : -1) * (24.0f + scramble(at / 1640 + i * 7) % 6);
    p.box(x, 16 + up * 26, 3.4f, 3.4f, 0.8f, mix(look.accent, look.background, up * up));
  }

  BuddyLook face = look;
  const float raised = !sipping ? 0 : t < 0.15f ? t / 0.15f : t > 0.85f ? (1 - t) / 0.15f : 1;
  if (struck) {
    face.mood = Mood::Calm;
    face.gazing = true;
    face.gazeX = -1;
    face.gazeY = 0.9f;
  } else if (raised == 1) {
    face.mood = Mood::Happy;  // for its closed eyes
  }
  const bool busy = !struck && !sipping;
  const float nod = !busy || ms % (3 * stroke) < 3 * stroke / 2 ? 0 : 0.9f;
  drawHead(p.moved(0, nod + raised), face, 0);
  if (pause == Pause::Idea) drawBulb(p, t, ms);

  // The laptop hides the rest of it; its paws take turns behind the lid.
  const bool leftDown = !busy || ms % (2 * stroke) < stroke;
  const bool rightDown = !busy || !leftDown;
  p.dot(-12, leftDown ? 18 : 20, 3.6f, p.coat.fur);
  if (!sipping) p.dot(12, rightDown ? 18 : 20, 3.6f, p.coat.fur);
  p.box(0, 0, 40, 19, 3, 0x5A5A68);
  p.box(0, 1.2f, 37.5f, 16.6f, 2.2f, 0x3A3A45);
  p.dot(0, 9.5f, 2.8f, look.accent);
  if (sipping) {
    const float x = 20 - raised * 13, y = 3 + raised * 12.5f;
    p.band(x + 5.5f, y + 4.5f, 3.6f, 2, 0, 360, 0xE0558F);
    p.box(x, y, 10, 9.5f, 2.2f, 0xFF6B9A);
    p.dot(x + 6.5f, y + 2.5f, 3.6f, p.coat.fur);
  }
}

}  // namespace

void drawBuddy(Gfx& g, float cx, float floorY, int size, const BuddyLook& look) {
  // Half a pixel off, so that at rest its edges fall between pixels and look crisp.
  const Coat& coat = coatNumbered(look.coat);
  const Pen p{g, cx - 0.5f, floorY - 0.5f, size / 48.0f, coat};
  const uint32_t ms = look.ms;
  if (look.mood == Mood::Asleep) return drawSleeping(p, look);
  if (look.mood == Mood::Work) return drawWorking(p, look);

  if (look.mood == Mood::Walk) {
    const float step = swing(ms, 520);
    const Pen body = p.moved(0, fabsf(step) * 1.2f);
    drawTail(body, ms, 700, -look.facing);
    body.box(0, 3, 30, 16, 7, coat.shade);
    const float ahead = look.facing * step * 2.5f;
    p.box(-8.5f + ahead, step > 0 ? step * 3 : 0, 12, 6, 3, coat.fur);
    p.box(8.5f - ahead, step < 0 ? -step * 3 : 0, 12, 6, 3, coat.fur);
    drawHead(body.moved(look.facing * 1.5f, 0), look, 0);
    return;
  }

  float lift = 0;
  float droop = 0;
  if (look.mood == Mood::Happy) lift = fabsf(swing(ms, 760)) * 8;
  if (look.mood == Mood::Tired) droop = 0.8f;
  const Pen body = p.moved(0, lift);
  drawTail(body, ms, look.mood == Mood::Calm || look.mood == Mood::Tired ? 2400 : 500, 1);
  body.box(0, 3, 30, 16, 7, coat.shade);
  drawFeet(body, 0, 0);

  float nod = 0;
  if (look.mood == Mood::Calm) nod = swing(ms, 3400) * 0.6f;
  if (look.mood == Mood::Alert) nod = fabsf(swing(ms, 900)) * 2;
  if (look.mood == Mood::Tired) nod = -1.5f;
  const Pen head = body.moved(0, nod);
  drawHead(head, look, droop);
  if (look.firefly >= 0) drawFirefly(p, look);

  if (look.mood == Mood::Happy) {
    const float wave = swing(ms, 380) * 3;
    body.line(-14, 12, -27, 23 + wave, 3.2f, coat.fur);
    body.line(14, 12, 27, 23 - wave, 3.2f, coat.fur);
  } else if (look.mood == Mood::Alert) {
    const float wave = swing(ms, 460) * 5;
    body.line(-14, 12, -27, 24 + wave, 3.2f, coat.fur);
  } else if (look.mood == Mood::Tired) {
    // A bead of sweat runs down the side of its head.
    const float down = (ms % 2200) / 2200.0f;
    if (down < 0.8f) {
      const float y = 44 - down * 18;
      head.tri(20, y, 25, y, 22.5f, y + 6, 0x6EC6FF);
      head.dot(22.5f, y, 2.6f, 0x6EC6FF);
    }
  }
}

void drawCrystalBall(Gfx& g, float cx, float floorY, int size, const BuddyLook& look) {
  const Pen p{g, cx - 0.5f, floorY - 0.5f, size / 48.0f, coatNumbered(look.coat)};
  const float y = 6, r = 11;
  p.box(0, y - r - 2.5f, 18, 5, 1.5f, 0x5237B5);
  p.dot(0, y, r, mix(C_BG, look.accent, 0.6f));
  // Mist goes round in it.
  const uint32_t turn = look.gazing ? 900 : 5200;
  for (int i = 0; i < 3; i++) {
    const float a = ((look.ms % turn) / (float)turn + i / 3.0f) * 6.2832f;
    p.dot(cosf(a) * 4.6f, y + sinf(a) * 3.8f, 3.6f, mix(look.accent, C_TEXT, 0.12f + i * 0.2f));
  }
  p.dot(-4.6f, y + 5.4f, 1.7f, 0xF4F0FF);  // a window is reflected in it
  if (look.gazing) {
    const float hover = swing(look.ms, 640) * 2;
    p.dot(-14.5f, y + 2 + hover, 3.8f, p.coat.fur);
    p.dot(14.5f, y + 2 - hover, 3.8f, p.coat.fur);
  }
}

const char* hatName(Hat hat) {
  switch (hat) {
    case Hat::Bow: return "a bow";
    case Hat::Headphones: return "headphones";
    case Hat::Beanie: return "a beanie";
    case Hat::Wizard: return "a wizard hat";
    case Hat::Crown: return "a crown";
    default: return "";
  }
}

const char* coatName(uint8_t coat) { return coatNumbered(coat).name; }
