#include "ui.h"

#include <math.h>
#include <string.h>
#include <time.h>

#include "board.h"
#include "screens.h"

#ifdef PIPNIK_S3
static Gfx frame;
static uint8_t orientation;
#ifdef PIPNIK_SIM
static uint16_t drawn[PIXELS];
static uint8_t brightness;
#else
static uint16_t *drawn;
#endif
#else
static MeterDisplay lcd;
static Gfx frame(&lcd);
alignas(4) static uint16_t drawn[PIXELS];    // memory for `frame`
// A copy of what the panel is showing. LovyanGFX 1.3.1 stalls for 28 ms if what it is to send
// starts 4 bytes before a multiple of 1024. No row does if this starts at a multiple of 8, as
// the length of a row is one too, whichever way up the meter is.
alignas(8) static uint16_t onPanel[PIXELS];
#endif

bool takeTurns(const Model& m) { return m.now % 8 >= 4; }

void fmtCountdown(int32_t secs, char* out, size_t n, bool brief) {
  const int days = secs / 86400;
  const int hours = (secs % 86400) / 3600;
  const int mins = (secs % 3600) / 60;
  if (secs < 60) {
    snprintf(out, n, "<1m");
  } else if (days > 0) {
    if (brief || hours == 0) {
      snprintf(out, n, "%dd", days);
    } else {
      snprintf(out, n, "%dd %dh", days, hours);
    }
  } else if (hours > 0) {
    if (brief || hours >= 10) {
      snprintf(out, n, "%dh", hours);  // past 10 hours the minutes are noise
    } else {
      snprintf(out, n, "%dh %02dm", hours, mins);
    }
  } else {
    snprintf(out, n, "%dm", mins);
  }
}

void fmtAge(uint32_t secs, char* out, size_t n) {
  if (secs < 3600) {
    snprintf(out, n, "%um ago", (unsigned)(secs / 60));
  } else if (secs < 2 * 86400) {
    snprintf(out, n, "%uh ago", (unsigned)(secs / 3600));
  } else {
    snprintf(out, n, "%ud ago", (unsigned)(secs / 86400));
  }
}

void fmtRunsOut(const Window& w, uint32_t now, char* out, size_t n) {
  char left[12];
  fmtCountdown(w.outAt > now ? (int32_t)(w.outAt - now) : 0, left, sizeof(left), true);
  snprintf(out, n, "out in %s", left);
}

void fmtElapsed(uint32_t secs, char* out, size_t n) {
  if (secs < 60) {
    snprintf(out, n, "%us", (unsigned)secs);
  } else if (secs < 100 * 60) {
    snprintf(out, n, "%um", (unsigned)(secs / 60));
  } else {
    snprintf(out, n, "%uh", (unsigned)(secs / 3600));
  }
}

int percentLeft(const Gauge& gauge, uint32_t now) {
  return gauge.limit ? 100 - (int)lroundf(usedOf(*gauge.limit, now)) : 0;
}

bool warnsSoon(const Gauge& gauge, const Model& m, char* out, size_t n) {
  if (!takeTurns(m)) return false;
  for (int i = 0; i < gauge.count; i++) {
    const Window& w = gauge.windows[i];
    if (!runsOut(w, m.now) || w.outAt >= m.now + SOON_SECS) continue;
    fmtRunsOut(w, m.now, out, n);
    return true;
  }
  return false;
}

static void fmtMinutes(uint32_t mins, char* out, size_t n) {
  if (mins < 60) {
    snprintf(out, n, "%um", (unsigned)mins);
  } else {
    snprintf(out, n, "%uh %02um", (unsigned)(mins / 60), (unsigned)(mins % 60));
  }
}

// Local time as set by the Mac, e.g. "8:14" and "Tue 22 Dec".
static void fmtClock(const Model& m, char* clock, size_t n, char* date, size_t dateN) {
  const time_t local = (time_t)m.now + m.utcOffset;
  struct tm t;
  gmtime_r(&local, &t);
  const int hour = m.clock24 ? t.tm_hour : (t.tm_hour + 11) % 12 + 1;
  snprintf(clock, n, m.clock24 ? "%02d:%02d" : "%d:%02d", hour, t.tm_min);
  if (date) strftime(date, dateN, m.clock24 ? "%a %d %b" : "%a %b %d", &t);
}

// One meter: big percentage on the left, window name and time-to-reset on the right,
// and a bar underneath with a tick marking how far through the window we are.
//
// The panel is only about 17 mm wide, so sizes are chosen for reading from a desk: the
// digits are as large as "100" allows, and nothing is smaller than a 13-pixel cap height.
// `roomy` is used when an account has a single window and so has space to spare.
static const int DIGIT_H = 34;  // cap height of the number font
static const int SUB_H = 13;    // cap height of the label font

static int meterHeight(bool roomy) { return DIGIT_H + (roomy ? 14 + 14 : 8 + 10) + 3; }

static void drawMeter(Gfx& g, int x, int y, int w, const Window& win, uint32_t accent,
                      const Model& m, bool roomy) {
  const uint32_t now = m.now;
  const bool live = m.linkUp;
  const bool expired = windowExpired(win, now);
  const float used = usedOf(win, now);

  uint32_t barColor = accent;
  uint32_t numColor = C_TEXT;
  if (!live) {
    barColor = C_DIM;  // the Mac has stopped sending: show the numbers as old
    numColor = C_SUB;
  } else if (used >= CRIT_PCT) {
    barColor = C_RED;
    numColor = C_RED;
  } else if (used >= WARN_PCT) {
    barColor = C_AMBER;
  }

  const lgfx::IFont* numFont = &fonts::FreeSansBold24pt7b;
  const lgfx::IFont* pctFont = &fonts::FreeSansBold9pt7b;
  const lgfx::IFont* subFont = &fonts::FreeSans9pt7b;
  const int baseline = y + DIGIT_H;

  char num[8];
  snprintf(num, sizeof(num), "%d", (int)lroundf(used));
  const int numW = widthOf(g, num, numFont);

  // Right column: which window this is, and how long until it resets. If the full
  // countdown would run into the number, fall back to its largest unit.
  char reset[16] = "";
  int resetW = 0;
  if (!expired && win.resetsAt > now) {
    const int32_t secs = (int32_t)(win.resetsAt - now);
    fmtCountdown(secs, reset, sizeof(reset), false);
    resetW = widthOf(g, reset, subFont);
    if (numW + 8 + resetW > w) {
      fmtCountdown(secs, reset, sizeof(reset), true);
      resetW = widthOf(g, reset, subFont);
    }
  }
  const int labelW = widthOf(g, win.label, subFont);
  int rightW = resetW > labelW ? resetW : labelW;

  // A limit that will not last until it resets takes turns showing when it runs out.
  const bool warn = live && runsOut(win, now);
  char out[16] = "";
  if (warn) {
    fmtRunsOut(win, now, out, sizeof(out));
    const int outW = widthOf(g, out, subFont);
    if (outW > rightW) rightW = outW;
  }

  text(g, num, x - 2, baseline, numFont, numColor, textdatum_t::baseline_left);
  // The percent sign is dropped when there is no room for it (in practice, at 100).
  if (numW + 2 + widthOf(g, "%", pctFont) + 6 + rightW <= w) {
    text(g, "%", x + numW + 1, baseline, pctFont, C_SUB, textdatum_t::baseline_left);
  }
  // The other screens of the rocket show what is left.
  if (m.ship && numW + 2 + widthOf(g, "used", TINY) + 6 + labelW <= w) {
    text(g, "used", x + numW + 2, y + SUB_H, TINY, C_SUB, textdatum_t::baseline_left);
  }
  text(g, win.label, x + w, y + SUB_H, subFont, C_SUB, textdatum_t::baseline_right);
  if (reset[0]) {
    const bool turn = warn && takeTurns(m);
    text(g, turn ? out : reset, x + w, baseline, subFont,
         turn ? C_AMBER : live ? C_TEXT : C_SUB, textdatum_t::baseline_right);
  }

  // Bar.
  const int barY = baseline + (roomy ? 14 : 8);
  const int barH = roomy ? 14 : 10;
  const int radius = barH / 2;
  g.fillSmoothRoundRect(x, barY, w, barH, radius, rgb(C_TRACK));
  if (used > 0) {
    int fillW = (int)lroundf(w * used / 100.0f);
    if (fillW < barH) fillW = barH;  // keep the rounded end visible at small values
    g.fillSmoothRoundRect(x, barY, fillW, barH, radius, rgb(barColor));
  }

  if (LARGE_PANEL) {
    for (int i = 1; i < 10; ++i) g.drawFastVLine(x + w * i / 10, barY, barH, rgb(0x121A30));
  }

  // Pace tick: the share of the window's time that has already passed. Usage to the
  // right of the tick means the limit is being spent faster than it refills.
  if (!expired && win.durMin > 0 && win.resetsAt > now) {
    const float total = win.durMin * 60.0f;
    float elapsed = 1.0f - (float)(win.resetsAt - now) / total;
    if (elapsed < 0) elapsed = 0;
    if (elapsed > 1) elapsed = 1;
    int tx = x + (int)lroundf((w - 2) * elapsed);
    g.fillRect(tx - 1, barY - 3, 4, barH + 6, rgb(C_BG));
    g.fillRect(tx, barY - 3, 2, barH + 6, rgb(C_TEXT));
  }
}

static void drawStatus(Gfx& g, int cx, int cy, const char* status) {
  char buf[sizeof(((Provider*)0)->status)];
  strlcpy(buf, status, sizeof(buf));
  char* second = strchr(buf, '\n');
  if (second) *second++ = '\0';
  const lgfx::IFont* font = &fonts::FreeSans9pt7b;
  if (second) {
    text(g, buf, cx, cy - 11, font, C_SUB, textdatum_t::middle_center);
    text(g, second, cx, cy + 11, font, C_SUB, textdatum_t::middle_center);
  } else {
    text(g, buf, cx, cy, font, C_SUB, textdatum_t::middle_center);
  }
}

void drawMark(Gfx& g, int cx, int cy, bool ready, uint32_t color) {
  if (ready) {
    stroke(g, cx - 6, cy, cx - 2, cy + 4, 1.3f, C_TEXT);
    stroke(g, cx - 2, cy + 4, cx + 4, cy - 4, 1.3f, C_TEXT);
  } else {
    g.fillSmoothCircle(cx, cy, 4, rgb(color));
  }
}

// An agent at work: a kitten in its account's colour, nodding along.
static void drawKitten(Gfx& g, int cx, int cy, uint32_t color, uint32_t ms) {
  const float y = cy + 0.5f + (ms % 640 < 320 ? 0 : 1);
  for (int side = -1; side <= 1; side += 2) {
    triangle(g, cx + side * 5.0f, y + 0.5f, cx + side * 4.6f, y - 6.5f, cx + side * 0.2f, y - 3, color);
  }
  stroke(g, cx - 0.8f, y, cx + 0.8f, y, 4.3f, color);
  g.drawFastVLine(cx - 2, (int)y - 1, 2, rgb(C_BG));
  g.drawFastVLine(cx + 2, (int)y - 1, 2, rgb(C_BG));
}

// Status mark, account name, and a note on the right. The note says when the numbers are not
// current ("no link", "3h ago"); otherwise how many agents are ready, or failing that the plan.
// Running agents have a screen of their own, see drawWork.
static void drawHeader(Gfx& g, int x, int y, int w, const Provider& p, const Model& m) {
  const lgfx::IFont* nameFont = LARGE_PANEL ? BOLD12 : BOLD;
  const int nameX = x + 14;
  const bool ready = m.linkUp && p.ready > 0;
  drawMark(g, x + 4, y + 15, ready, m.linkUp ? p.color : C_DIM);
  text(g, p.name, nameX, y + 21, nameFont, m.linkUp ? C_TEXT : C_SUB, textdatum_t::baseline_left);
  const int nameEnd = nameX + widthOf(g, p.name, nameFont);

  char note[20] = "";
  bool noteMatters = true;
  uint32_t noteColor = C_SUB;
  if (!m.linkUp) {
    strlcpy(note, "no link", sizeof(note));
  } else if (p.fetchedAt && m.now > p.fetchedAt && m.now - p.fetchedAt >= STALE_SECS) {
    fmtAge(m.now - p.fetchedAt, note, sizeof(note));
  } else if (ready) {
    snprintf(note, sizeof(note), "%u ready", (unsigned)p.ready);
    noteColor = C_TEXT;
  } else {
    strlcpy(note, p.plan, sizeof(note));
    noteMatters = false;
  }
  if (note[0]) {
    // The plan name is decoration, so it is left out rather than crowd the account name.
    if (noteMatters || nameEnd + 10 + widthOf(g, note, LARGE_PANEL ? SMALL : TINY) <= x + w) {
      text(g, note, x + w, y + (LARGE_PANEL ? 5 : 8), LARGE_PANEL ? SMALL : TINY, noteColor, textdatum_t::top_right);
    }
  }
}

// One of two accounts.
static void drawPanel(Gfx& g, int px, int py, int pw, int ph, const Provider& p, const Model& m) {
  const int pad = LARGE_PANEL ? 18 : 10;
  const int x = px + pad;
  const int w = pw - 2 * pad;
  drawHeader(g, x, py + (LARGE_PANEL ? 11 : 0), w, p, m);
  const int top = py + (LARGE_PANEL ? 44 : 32);
  const int bottom = py + ph - 4;
  const int avail = bottom - top;
  if (p.nWin == 0) {
    drawStatus(g, px + pw / 2, top + avail / 2 - 4, p.status[0] ? p.status : "no data");
  } else if (p.nWin == 1) {
    // With room to spare, the meter moves up a little to let the companion walk below it.
    const int up = m.buddy.shown ? (LARGE_PANEL ? 30 : 12) : 0;
    drawMeter(g, x, top + (avail - meterHeight(true)) / 2 - up, w, p.win[0], p.color, m, true);
  } else {
    const int slot = avail / 2;
    for (int i = 0; i < 2; i++) {
      drawMeter(g, x, top + i * slot + (slot - meterHeight(false)) / 2, w, p.win[i], p.color, m,
                false);
    }
  }
}

// ---------------------------------------------------------------------------
// The companion's part in each screen
// ---------------------------------------------------------------------------

static bool hasBuddy(const Model& m) { return m.buddy.shown; }

BuddyLook lookFor(const Model& m, Mood mood) {
  BuddyLook look;
  look.mood = mood;
  if (LARGE_PANEL) look.background = 0x131D3D;
  look.hat = (Hat)m.buddy.hat;
  look.coat = m.buddy.coat;
  look.ms = m.ms;
  return look;
}

Mood restingMood(const Model& m) {
  if (m.cheerUntil) return Mood::Happy;
  if (m.greetUntil) return Mood::Alert;
  if ((m.away || !m.linkUp) && !m.awakeUntil) return Mood::Asleep;  // a press wakes it up
  return fullest(m) >= CRIT_PCT ? Mood::Tired : Mood::Calm;
}

uint32_t workColor(const Model& m) {
  const Provider* at[MAX_PROVIDERS];
  int n = 0;
  for (const Provider& p : m.prov) {
    if (p.present && p.running) at[n++] = &p;
  }
  return n ? at[m.ms / 2000 % n]->color : C_BUDDY;
}

void drawConfetti(Gfx& g, int W, int y0, int y1, uint32_t ms) {
  const int tall = y1 - y0;
  for (int i = 0; i < 26; i++) {
    const uint32_t r = scramble(i + 1);
    const uint32_t takes = tall * (12 + r % 13);  // milliseconds from top to bottom
    const int fall = (int)((ms + (r >> 8)) % takes * tall / takes);
    const int x = (int)((r >> 16) % W) + (int)(sinf((ms + r) % 2513 / 400.0f) * 5);
    const bool flat = (ms / 180 + i) % 2;
    const int h = flat ? 2 : 5;
    if (fall + h < tall) g.fillRect(x, y0 + fall, flat ? 5 : 3, h, rgb(PARTY_COLORS[r % 6]));
  }
}

static void drawSnow(Gfx& g, int W, int H, uint32_t ms) {
  for (int i = 0; i < 24; i++) {
    const uint32_t r = scramble(i + 101);
    const float size = 0.8f + r % 5 * 0.3f;
    const uint32_t takes = (uint32_t)(24000 / size);
    const float y = (ms + (r >> 8)) % takes / (float)takes * (H + 8) - 4;
    const float x = (r >> 16) % W + sinf((ms + r) % 5027 / 800.0f) * 5;
    stroke(g, x, y, x, y, size, 0xC8D2E6);
  }
}

// ---------------------------------------------------------------------------
// Usage
// ---------------------------------------------------------------------------

// `x` is its middle. The spot on it shows that it rolls.
static void drawBall(Gfx& g, float x, float floorY, float radius) {
  const float y = floorY - radius;
  const float turned = x / radius;
  stroke(g, x, y, x, y, radius, 0xFF6B9A);
  const float sx = x + cosf(turned) * radius * 0.45f, sy = y + sinf(turned) * radius * 0.45f;
  stroke(g, sx, sy, sx, sy, radius * 0.3f, 0xFFD0DE);
}

void remark(const Model& m, uint32_t n, char* out, size_t size) {
  const time_t local = (time_t)m.now + m.utcOffset;
  struct tm t;
  gmtime_r(&local, &t);
  const bool late = t.tm_hour >= 22 || t.tm_hour < 5;
  const unsigned runs = m.today.finished, best = m.tower.best();
  char lines[10][20] = {"what's next?", "meow!", "ask me anything!"};
  int count = 3;
  if (runs) snprintf(lines[count++], 20, runs == 1 ? "%u run today" : "%u runs today", runs);
  if (m.today.streak >= 2) snprintf(lines[count++], 20, "%u days in a row!", (unsigned)m.today.streak);
  if (m.buddy.progress >= 80) snprintf(lines[count++], 20, "nearly level %u!", m.buddy.level + 1u);
  snprintf(lines[count++], 20, best ? "beat %u floors?" : "play Tower?", best);
  if (late || t.tm_hour < 11) snprintf(lines[count++], 20, late ? "late, isn't it?" : "good morning!");
  if (t.tm_wday == 5 && t.tm_hour >= 12) snprintf(lines[count++], 20, "it's Friday!");
  if (t.tm_mon == 11 && t.tm_mday >= 24 && t.tm_mday <= 26) snprintf(lines[count++], 20, "happy holidays!");
  strlcpy(out, lines[n % count], size);
}

// A speech bubble with its point at `x`, which it is to the right of, or to the left. It
// takes a moment to open.
static void drawBubble(Gfx& g, float x, int bottom, bool toRight, const char* s, uint32_t age) {
  static const uint32_t COLOR = 0x35304A;
  static const int TALL = 22;
  const int side = toRight ? 1 : -1;
  const float open = age < 160 ? age / 160.0f : 1;
  const float near = x + side * 6, far = near + side * (widthOf(g, s, TINY) + 14) * open;
  const float mid = bottom - TALL / 2.0f;
  triangle(g, x, mid + 3, near + side * 3, mid - 4, near + side * 3, mid + 5, COLOR);
  if (fabsf(far - near) > 12) {
    roundBox(g, toRight ? near : far, bottom - TALL, toRight ? far : near, bottom, 7, COLOR);
  }
  if (open == 1) text(g, s, (int)((near + far) / 2), (int)mid, TINY, C_TEXT, textdatum_t::middle_center);
}

// The same over its head, for when there is no room on either side.
static void drawBubbleAbove(Gfx& g, float x, int y, int left, int right, const char* s, uint32_t age) {
  static const uint32_t COLOR = 0x35304A;
  static const int TALL = 22;
  const float open = age < 160 ? age / 160.0f : 1;
  const float reach = (widthOf(g, s, TINY) + 14) / 2.0f;
  const float mid = x < left + reach + 4 ? left + reach + 4 : x > right - reach - 4 ? right - reach - 4 : x;
  triangle(g, x, y, x - 4, y - 7, x + 4, y - 7, COLOR);
  if (reach * open > 6) roundBox(g, mid - reach * open, y - 5 - TALL, mid + reach * open, y - 5, 7, COLOR);
  if (open == 1) text(g, s, (int)mid, y - 5 - TALL / 2, TINY, C_TEXT, textdatum_t::middle_center);
}

// Where a screen has room at the bottom, the companion lives there: it stands about for a while,
// then strolls to the other side. While it stands it may have something to say, or a firefly comes
// by, or a ball that it runs after.
static void drawStroller(Gfx& g, int left, int right, int floorY, int size, const Model& m) {
  static const uint32_t STAND = 9000, WALK = 5000, LEG = STAND + WALK;
  static const uint32_t BALL_FROM = STAND - 1000, BALL_ROLLS = 5600;
  static const uint32_t SPEAKS_AT = 1500, SPEAKS = 5500;
  const int panelLeft = left, panelRight = right;
  BuddyLook look = lookFor(m, restingMood(m));
  float at = 1;
  float ball = -1;  // how far it has rolled, 0 to 1
  char says[20] = "";
  uint32_t saidFor = 0;
  if (look.mood == Mood::Tired && m.ms % LEG < SPEAKS) {
    strlcpy(says, "running low...", sizeof(says));
    saidFor = m.ms % LEG;
  }
  if (look.mood != Mood::Tired && look.mood != Mood::Asleep) {
    const uint32_t t = m.ms % (2 * LEG);
    const bool back = t >= LEG;
    const uint32_t leg = t % LEG;
    at = leg < STAND ? 0 : (leg - STAND) / (float)WALK;
    if (back) at = 1 - at;
    if (leg >= STAND && look.mood == Mood::Calm) {
      look.mood = Mood::Walk;
      look.facing = back ? -1 : 1;
    }
    const uint32_t luck = scramble(m.ms / LEG) % 10;
    if (luck < 2 && leg > 1000 && leg < STAND - 1000 && look.mood == Mood::Calm) {
      look.firefly = (leg - 1000) / (float)(STAND - 2000);
    } else if (luck < 7 && leg > SPEAKS_AT && leg < SPEAKS_AT + SPEAKS && look.mood == Mood::Calm) {
      remark(m, scramble(m.ms / LEG + 77), says, sizeof(says));
      saidFor = leg - SPEAKS_AT;
    } else if (luck >= 7 && leg >= BALL_FROM && leg < BALL_FROM + BALL_ROLLS) {
      ball = (leg - BALL_FROM) / (float)BALL_ROLLS;
      if (back) ball = 1 - ball;
    }
  }
  // Curled up, it takes more room on its right.
  if (look.mood == Mood::Asleep) right -= 8;
  const int margin = size / 2 + 8;
  const float x = left + margin + at * (right - left - 2 * margin);
  drawBuddy(g, x, floorY, size, look);
  if (m.greetUntil && look.mood == Mood::Alert) {
    strlcpy(says, "welcome back!", sizeof(says));
    saidFor = GREET_MS - (m.greetUntil - m.ms);
  }
  if (says[0]) {
    const bool toRight = x < (panelLeft + panelRight) / 2;
    if (size > 40) {
      drawBubbleAbove(g, x, floorY - size * 3 / 2, panelLeft, panelRight, says, saidFor);
    } else {
      drawBubble(g, x + (toRight ? 1 : -1) * size * 2 / 3, floorY - size / 4, toRight, says, saidFor);
    }
  }
  if (ball >= 0) {
    const float radius = size * 0.15f;
    g.setClipRect(panelLeft, 0, panelRight - panelLeft, g.height());
    drawBall(g, panelLeft - radius + ball * (panelRight - panelLeft + 2 * radius), floorY - 0.5f, radius);
    g.clearClipRect();
  }
}

// A single account has the whole screen to itself, and the companion more room than usual.
static void drawOnlyAccount(Gfx& g, int W, int H, const Provider& p, const Model& m) {
  static const int PAD = LARGE_PANEL ? 18 : 10, GAP = 24;
  const bool landscape = W > H;
  const int size = LARGE_PANEL ? (landscape ? 59 : 88) : landscape ? 34 : p.nWin < 2 ? 68 : 44;  // of the companion, if there is one
  const int top = LARGE_PANEL ? 48 : 32;
  const int bottom = H - (!hasBuddy(m) ? 4 : landscape && !LARGE_PANEL ? 52 : size * 3 / 2 + 28);
  drawHeader(g, PAD, LARGE_PANEL ? 11 : landscape ? 0 : 3, W - 2 * PAD, p, m);
  if (!p.nWin) {
    drawStatus(g, W / 2, (top + bottom) / 2, p.status[0] ? p.status : "no data");
  } else {
    // Its limits are side by side, or one under the other.
    const int w = landscape ? (W - 2 * PAD - (p.nWin - 1) * GAP) / p.nWin : W - 2 * PAD;
    const int h = landscape ? bottom - top : (bottom - top) / p.nWin;
    for (int i = 0; i < p.nWin; i++) {
      const int x = PAD + (landscape ? i * (w + GAP) : 0), y = top + (landscape ? 0 : i * h);
      drawMeter(g, x, y + (h - meterHeight(true)) / 2, w, p.win[i], p.color, m, true);
    }
  }
  if (hasBuddy(m)) drawStroller(g, 0, W, H - 2, size, m);
}

static void drawUsage(Gfx& g, int W, int H, const Model& m) {
  if (m.prov[0].present && !m.prov[1].present) return drawOnlyAccount(g, W, H, m.prov[0], m);
  const bool landscape = W > H;
  const int pw = landscape ? W / 2 : W;
  const int ph = landscape ? H : H / 2;
  int roomy = -1;
  for (int i = 0; i < MAX_PROVIDERS; i++) {
    if (!m.prov[i].present) continue;
    drawPanel(g, landscape ? i * pw : 0, landscape ? 0 : i * ph, pw, ph, m.prov[i], m);
    if (m.prov[i].nWin == 1) roomy = i;
  }
  if (landscape) {
    g.fillRect(W / 2, 12, 1, H - 24, rgb(C_DIVIDER));
  } else {
    g.fillRect(12, H / 2, W - 24, 1, rgb(C_DIVIDER));
  }
  if (roomy >= 0 && hasBuddy(m)) {
    const int left = landscape ? roomy * pw : 0;
    drawStroller(g, left, left + pw, landscape ? H - 2 : (roomy + 1) * ph - 1, LARGE_PANEL ? 49 : 30, m);
  }
}

void fitText(Gfx& g, const char* s, int x, int y, int maxW, const lgfx::IFont* font,
             uint32_t color, textdatum_t datum) {
  char buf[40];
  strlcpy(buf, s, sizeof(buf));
  size_t n = strlen(buf);
  while (n > 1 && widthOf(g, buf, font) > maxW) {
    n--;
    strlcpy(buf + n, "..", sizeof(buf) - n);
  }
  text(g, buf, x, y, font, color, datum);
}

void drawWrapped(Gfx& g, const char* s, int cx, int cy, int maxW, int pitch, const lgfx::IFont* font,
                 uint32_t color) {
  char lines[6][24] = {};
  int n = 0;
  while (*s && n < 6) {
    const size_t word = strcspn(s, " \n");
    char longer[48];
    snprintf(longer, sizeof(longer), "%s%s%.*s", lines[n], lines[n][0] ? " " : "", (int)word, s);
    if (lines[n][0] && widthOf(g, longer, font) > maxW) {
      n++;  // and try the same word again
      continue;
    }
    strlcpy(lines[n], longer, sizeof(lines[n]));
    s += word;
    while (*s == ' ' || *s == '\n') s++;
  }
  for (int i = 0; i <= n && i < 6; i++) {
    text(g, lines[i], cx, cy + (2 * i - n) * pitch / 2, font, color, textdatum_t::middle_center);
  }
}

// It rests at the start, moves until its end shows, rests again and starts over.
void scrollText(Gfx& g, const char* s, int x, int y, int w, const lgfx::IFont* font, uint32_t color,
                uint32_t ms) {
  const int over = widthOf(g, s, font) - w;
  if (over <= 0) return text(g, s, x, y, font, color, textdatum_t::baseline_left);
  static const uint32_t REST = 2500, PER_PIXEL = 35;
  const uint32_t t = ms % (2 * REST + over * PER_PIXEL);
  const int shift = t < REST ? 0 : t < REST + over * PER_PIXEL ? (int)((t - REST) / PER_PIXEL) : over;
  g.setClipRect(x, y - 16, w, 22);
  text(g, s, x - shift, y, font, color, textdatum_t::baseline_left);
  g.clearClipRect();
}

// Where the usage strip starts on the full-screen views that have one.
static int stripTop(int W, int H) { return H - (W > H ? 32 : 58); }

// The gauges, along the bottom of the screen: how much is used, or on the rocket how much is left,
// like in its tanks.
static void drawUsageStrip(Gfx& g, int W, int H, const Model& m) {
  const bool landscape = W > H;
  const lgfx::IFont* small = &fonts::FreeSans9pt7b;
  const lgfx::IFont* bold = &fonts::FreeSansBold9pt7b;
  Gauge gauges[MAX_GAUGES];
  const int count = gaugesFor(m, gauges);
  for (int i = 0; i < count; i++) {
    const Gauge& gauge = gauges[i];
    const Provider& p = *gauge.account;
    const float place = count == 1 ? 0.5f : i;  // a single one goes in the middle
    const int x = landscape ? (int)(place * W / 2) + 10 : 10;
    const int w = landscape ? W / 2 - 20 : W - 20;
    const int y = stripTop(W, H) + (landscape ? 21 : 22 + (int)(place * 24));
    const float used = gauge.limit ? usedOf(*gauge.limit, m.now) : 0;
    char pct[16] = "--";
    const int percentUsed = (int)lroundf(used);
    if (gauge.limit) snprintf(pct, sizeof(pct), "%d%%", m.ship ? percentLeft(gauge, m.now) : percentUsed);
    drawMark(g, x + 4, y - 6, p.ready > 0 && (gauge.ofAccount() || i == 0), p.color);
    text(g, gauge.name, x + 14, y, small, C_SUB, textdatum_t::baseline_left);
    uint32_t color = used >= CRIT_PCT ? C_RED : used >= WARN_PCT ? C_AMBER : C_TEXT;
    const bool warn = warnsSoon(gauge, m, pct, sizeof(pct));
    if (warn) color = C_AMBER;
    int right = x + w;
    if (m.ship && gauge.limit && !warn && !percentUsed) {
      strlcpy(pct, "full", sizeof(pct));  // "100% left" is too long
    } else if (m.ship && gauge.limit && !warn) {
      text(g, "left", right, y, TINY, C_SUB, textdatum_t::baseline_right);
      right -= widthOf(g, "left", TINY) + 3;
    }
    text(g, pct, right, y, warn ? small : bold, color, textdatum_t::baseline_right);
  }
}

// ---------------------------------------------------------------------------
// Running
// ---------------------------------------------------------------------------

// Shown for as long as any agent is running: a turning ring with an arc in the colour of
// each account at work, how many agents that is, and which projects they are in. Finished
// ones are listed too, with a check. When the last one finishes, the ring closes and the
// screen stays a moment longer to say so.
static void drawWork(Gfx& g, int W, int H, const Model& m) {
  const bool landscape = W > H;
  const int band = stripTop(W, H);
  const int cx = landscape ? (LARGE_PANEL ? 100 : 66) : W / 2;
  const int cy = LARGE_PANEL ? (landscape ? 114 : 94) : landscape ? 56 : 54;
  const float radius = LARGE_PANEL ? 76 : 43.5f;
  const int thick = 8;
  const int total = totalRunning(m);
  const bool done = total == 0;
  if (done) drawConfetti(g, W, 0, band, m.ms);

  int accounts = 0;
  for (const Provider& p : m.prov) accounts += p.present && p.running;
  float at = (m.ms % 1600) * 360.0f / 1600.0f;
  arc(g, cx, cy, radius, thick, 0, 360, done ? C_FINISHED : C_TRACK);
  for (const Provider& p : m.prov) {
    if (!p.present || !p.running) continue;
    arc(g, cx, cy, radius, thick, at, at + 240.0f / accounts, p.color);
    at += 360.0f / accounts;
  }

  // The companion sits in the ring with the count underneath; without it, the count does.
  char num[8];
  snprintf(num, sizeof(num), "%d", total);
  const int labelY = cy + (LARGE_PANEL ? 119 : 72);
  if (hasBuddy(m)) {
    const bool idle = done || m.cheerUntil || m.greetUntil;
    BuddyLook look = lookFor(m, done ? Mood::Happy : idle ? restingMood(m) : Mood::Work);
    look.accent = workColor(m);
    look.agents = total;
    drawBuddy(g, cx, cy + (LARGE_PANEL ? 46 : 25), LARGE_PANEL ? 80 : 42, look);
  } else if (!done) {
    text(g, num, cx, cy, BOLD24, C_TEXT, textdatum_t::middle_center);
  }
  if (done) {
    text(g, "ALL DONE", cx, labelY, landscape ? BOLD : BOLD12, C_TEXT, textdatum_t::baseline_center);
  } else if (hasBuddy(m)) {
    const lgfx::IFont* word = landscape && !LARGE_PANEL ? BOLD : BOLD12;
    const int numW = widthOf(g, num, BOLD18);
    int left = cx - (numW + 6 + widthOf(g, "RUNNING", word)) / 2;
    if (left < 4) left = 4;
    text(g, num, left, labelY, BOLD18, C_TEXT, textdatum_t::baseline_left);
    text(g, "RUNNING", left + numW + 6, labelY, word, C_TEXT, textdatum_t::baseline_left);
  } else {
    text(g, "RUNNING", cx, labelY, landscape ? BOLD : BOLD12, C_TEXT, textdatum_t::baseline_center);
  }

  // Projects, centred in the space beside the ring (landscape) or below it.
  const int pitch = LARGE_PANEL ? (landscape ? 40 : 32) : 25;
  const int left = LARGE_PANEL ? (landscape ? 202 : 20) : landscape ? 142 : 12;
  const int right = W - 10;
  const int top = landscape ? 0 : labelY + 6;
  const int lines = m.nJobs + (m.moreJobs ? 1 : 0);
  int y = top + (band - top - lines * pitch) / 2 + 18;
  for (int i = 0; i < m.nJobs; i++, y += pitch) {
    const Job& job = m.jobs[i];
    char note[20] = "";
    char took[10] = "";
    if (!job.ready && job.since && m.now >= job.since) fmtElapsed(m.now - job.since, took, sizeof(took));
    if (job.count > 1) {
      snprintf(note, sizeof(note), took[0] ? "x%u  %s" : "x%u", (unsigned)job.count, took);
    } else {
      strlcpy(note, took, sizeof(note));
    }
    int end = right;
    if (note[0]) {
      text(g, note, right, y + 3, TINY, C_SUB, textdatum_t::bottom_right);
      end -= widthOf(g, note, TINY) + 6;
    }
    if (job.ready || !hasBuddy(m)) {
      drawMark(g, left + 4, y - 6, job.ready, m.prov[job.prov].color);
    } else {
      drawKitten(g, left + 4, y - 6, m.prov[job.prov].color, m.ms + i * 230);
    }
    scrollText(g, job.project, left + 16, y, end - left - 16, LARGE_PANEL ? BOLD : SMALL, job.ready ? C_SUB : C_TEXT,
               m.ms);
  }
  if (m.moreJobs) {
    char more[12];
    snprintf(more, sizeof(more), "+%u more", (unsigned)m.moreJobs);
    text(g, more, left + 16, y, SMALL, C_SUB, textdatum_t::baseline_left);
  }

  g.fillRect(10, band, W - 20, 1, rgb(C_DIVIDER));
  drawUsageStrip(g, W, H, m);
}

// ---------------------------------------------------------------------------
// Needs input
// ---------------------------------------------------------------------------

// Full-screen alert: an agent is blocked until the user answers it. Deliberately nothing
// like the other screens, so it is noticeable from the corner of an eye. A strip along the
// bottom keeps the usage numbers in view while the alert holds the screen.
static void drawAsk(Gfx& g, int W, int H, const Model& m) {
  const bool landscape = W > H;
  const Ask& a = m.ask;
  const int band = stripTop(W, H);
  const bool buddy = hasBuddy(m);
  if (LARGE_PANEL) {
    static const uint32_t alert[] = {0x1944B5, 0x2565E5, 0x13368E};
    gradient(g, alert, 3, band);
  } else {
    g.fillRect(0, 0, W, band, rgb(C_ASK));
  }

  // Which account, and how long it has been waiting.
  char wait[16] = "";
  if (a.since && m.now >= a.since) {
    fmtCountdown((int32_t)(m.now - a.since), wait, sizeof(wait), true);
  }
  const int pad = LARGE_PANEL ? 19 : 10;
  text(g, m.prov[a.prov].name, pad, pad + 12, BOLD, C_TEXT, textdatum_t::baseline_left);
  text(g, wait, W - pad, pad + 12, SMALL, C_TEXT, textdatum_t::baseline_right);

  char more[20] = "";
  if (a.more) snprintf(more, sizeof(more), "+%u more waiting", (unsigned)a.more);
  char hint[32] = "";
  if (a.app[0]) snprintf(hint, sizeof(hint), "press: open %s", a.app);
  BuddyLook look = lookFor(m, Mood::Alert);
  look.background = C_ASK;
  int hop = 0;  // the companion loses its patience after a while
  if (waitsLong(m) && m.ms % 1500 < 900) {
    const float t = m.ms % 1500 % 450 / 450.0f;
    hop = (int)(40 * t * (1 - t));
  }

  if (LARGE_PANEL) {
    const int cx = landscape && buddy ? 312 : W / 2;
    const int room = landscape && buddy ? 313 : W - 28;
    const int y = landscape ? 96 : buddy ? 231 : 151;
    if (buddy) {
      const int bx = landscape ? 86 : cx, by = landscape ? 147 : 116;
      for (int r : {67, 77}) g.drawCircle(bx, by, r, rgb(0x5088F2));
      drawBuddy(g, bx, by + 53 - hop, 91, look);
    }
    text(g, "NEEDS INPUT", cx, y, BOLD18, C_TEXT, textdatum_t::baseline_center);
    fitText(g, a.project, cx, y + 39, room, BOLD12, C_TEXT, textdatum_t::baseline_center);
    fitText(g, a.why, cx, y + 67, room, SMALL, 0xE1EDFF, textdatum_t::baseline_center);
    text(g, more, cx, y + 92, SMALL, C_TEXT, textdatum_t::baseline_center);
    if (a.app[0]) {
      snprintf(hint, sizeof(hint), "Tap to open %s", a.app);
      const int w = room - 16;
      g.fillSmoothRoundRect(cx - w / 2, band - 64, w, 44, 12, rgb(0xEDF4FF));
      fitText(g, hint, cx, band - 36, w - 18, BOLD, 0x103481, textdatum_t::baseline_center);
    }
  } else if (landscape) {
    const int left = buddy ? 72 : 0;
    const int cx = (left + W) / 2;
    if (buddy) drawBuddy(g, 42, 106 - hop, 52, look);
    text(g, "NEEDS INPUT", cx, 60, BOLD18, C_TEXT, textdatum_t::baseline_center);
    fitText(g, a.project, cx, 86, W - left - 16, BOLD12, C_TEXT, textdatum_t::baseline_center);
    char line[44];
    snprintf(line, sizeof(line), a.more ? "%s, +%u more" : "%s", a.why, (unsigned)a.more);
    text(g, line, cx, 109, SMALL, C_TEXT, textdatum_t::baseline_center);
    text(g, hint, cx, band - 4, TINY, C_TEXT, textdatum_t::bottom_center);
  } else {
    const int cx = W / 2;
    const int y = buddy ? 130 : 92;
    if (buddy) drawBuddy(g, cx, 98 - hop, 52, look);
    text(g, "NEEDS", cx, y, BOLD18, C_TEXT, textdatum_t::baseline_center);
    text(g, "INPUT", cx, y + 32, BOLD18, C_TEXT, textdatum_t::baseline_center);
    fitText(g, a.project, cx, y + 59, W - 16, BOLD, C_TEXT, textdatum_t::baseline_center);
    text(g, a.why, cx, y + 80, SMALL, C_TEXT, textdatum_t::baseline_center);
    text(g, more, cx, y + 101, SMALL, C_TEXT, textdatum_t::baseline_center);
    text(g, hint, cx, band - 4, TINY, C_TEXT, textdatum_t::bottom_center);
  }
  drawUsageStrip(g, W, H, m);
}

// ---------------------------------------------------------------------------
// Today
// ---------------------------------------------------------------------------

// `brief` is what to call it if the value leaves no room for its full name.
static void drawStat(Gfx& g, int x, int right, int y, const char* value, const char* label,
                     const char* brief) {
  text(g, value, x, y, BOLD, C_TEXT, textdatum_t::baseline_left);
  const bool fits = widthOf(g, value, BOLD) + 8 + widthOf(g, label, SMALL) <= right - x;
  text(g, fits ? label : brief, right, y, SMALL, C_SUB, textdatum_t::baseline_right);
}

// Runs finished on each of the last seven days, today on the right.
static void drawWeek(Gfx& g, int x, int y, int w, int h, const Model& m) {
  uint16_t most = 1;
  for (uint16_t n : m.today.week) most = n > most ? n : most;
  const int gap = 5;
  const int barW = (w - gap * (WEEK_DAYS - 1)) / WEEK_DAYS;
  for (int i = 0; i < WEEK_DAYS; i++) {
    const int left = x + i * (barW + gap);
    int tall = m.today.week[i] * h / most;
    if (tall < 3) tall = m.today.week[i] ? 3 : 2;
    const uint32_t color = !m.today.week[i] ? C_TRACK : i == WEEK_DAYS - 1 ? C_BUDDY : C_DIM;
    g.fillRect(left, y + h - tall, barW, tall, rgb(color));
  }
}

// What the agents got done today, and how the companion is coming along.
static void drawToday(Gfx& g, int W, int H, const Model& m) {
  const bool landscape = W > H;
  const bool buddy = hasBuddy(m);
  char clock[8], date[16];
  fmtClock(m, clock, sizeof(clock), date, sizeof(date));

  if (LARGE_PANEL) {
    const int cx = landscape ? 106 : W / 2;
    text(g, date, 18, 32, SMALL, 0xB6C6EA, textdatum_t::baseline_left);
    text(g, clock, W - 18, 32, BOLD12, C_TEXT, textdatum_t::baseline_right);
    const int floor = landscape ? 194 : 166;
    if (buddy) {
      BuddyLook look = lookFor(m, totalRunning(m) && !m.cheerUntil && !m.greetUntil ? Mood::Work : restingMood(m));
      look.accent = workColor(m);
      look.agents = totalRunning(m);
      drawBuddy(g, cx, floor, 96, look);
      char caption[44];
      snprintf(caption, sizeof(caption), "%s  /  Level %u", m.buddy.name, (unsigned)m.buddy.level);
      fitText(g, caption, cx, floor + 27, 196, BOLD, 0xDDD4FF, textdatum_t::baseline_center);
      const int fill = 152 * m.buddy.progress / 100;
      g.fillRoundRect(cx - 76, floor + 38, 152, 6, 3, rgb(0x30395A));
      if (fill) g.fillRoundRect(cx - 76, floor + 38, fill, 6, fill < 6 ? 0 : 3, rgb(C_BUDDY));
    } else {
      text(g, "Today", cx, floor - 25, BOLD18, C_TEXT, textdatum_t::baseline_center);
    }
    const int x = landscape ? 216 : 20, right = W - 20;
    const Today& t = m.today;
    const char* labels[] = {"Finished", "Worked", "Longest run", "Kept waiting"};
    const uint32_t values[] = {t.finished, t.worked, t.longest, t.waited};
    char value[24];
    for (int i = 0; i < 4; ++i) {
      const int y = (landscape ? 71 : 247) + i * 32;
      if (i) fmtMinutes(values[i], value, sizeof(value));
      else snprintf(value, sizeof(value), "%u", (unsigned)t.finished);
      text(g, labels[i], x, y, SMALL, 0xBAC6E1, textdatum_t::baseline_left);
      text(g, value, right, y, BOLD, C_TEXT, textdatum_t::baseline_right);
      g.drawFastHLine(x, y + 10, right - x, rgb(0x263050));
    }
    if (t.streak >= 2) {
      snprintf(value, sizeof(value), "%u days in a row", (unsigned)t.streak);
      text(g, value, landscape ? cx : right, landscape ? 272 : H - 101, SMALL, C_BUDDY,
           landscape ? textdatum_t::baseline_center : textdatum_t::baseline_right);
    }
    text(g, "Daily runs", x, H - 101, BOLD, C_TEXT, textdatum_t::baseline_left);
    const int step = (right - x) / 7;
    const int day = ((int64_t(m.now) + m.utcOffset) / 86400 + 4) % 7;
    const char* days[] = {"Su", "Mo", "Tu", "We", "Th", "Fr", "Sa"};
    uint16_t peak = 1;
    for (auto n : t.week) if (n > peak) peak = n;
    for (int i = 0; i < 7; ++i) {
      const int mid = x + i * step + step / 2, h = 3 + 54 * t.week[i] / peak;
      g.fillRoundRect(mid - 11, H - 36 - h, 22, h, h < 8 ? 1 : 4, rgb(i == 6 ? C_BUDDY : 0x526CB1));
      text(g, days[(day + i + 1) % 7], mid, H - 15, TINY, i == 6 ? C_TEXT : C_SUB, textdatum_t::baseline_center);
    }
    return;
  }

  const int side = landscape ? 132 : W;  // width of the part with the companion
  const int cx = side / 2;
  if (landscape) {
    text(g, clock, cx, 22, BOLD, C_TEXT, textdatum_t::baseline_center);
    text(g, date, W - 10, 22, SMALL, C_SUB, textdatum_t::baseline_right);
    text(g, "TODAY", side + 10, 22, BOLD, C_TEXT, textdatum_t::baseline_left);
  } else {
    text(g, date, 10, 22, SMALL, C_SUB, textdatum_t::baseline_left);
    text(g, clock, W - 10, 22, BOLD, C_TEXT, textdatum_t::baseline_right);
  }

  if (buddy) {
    const bool working = totalRunning(m) && !m.cheerUntil && !m.greetUntil;
    BuddyLook look = lookFor(m, working ? Mood::Work : restingMood(m));
    look.accent = workColor(m);
    look.agents = totalRunning(m);
    const int floorY = landscape ? 118 : 127;
    drawBuddy(g, cx, floorY, 60, look);
    // Name and level, with a bar filling up towards the next one. A streak has its turns.
    char level[20];
    if (m.today.streak >= 2 && takeTurns(m)) {
      snprintf(level, sizeof(level), "%u days in a row", (unsigned)m.today.streak);
      text(g, level, cx, floorY + 22, SMALL, C_TEXT, textdatum_t::baseline_center);
    } else {
      snprintf(level, sizeof(level), "level %u", (unsigned)m.buddy.level);
      const int nameW = widthOf(g, m.buddy.name, BOLD);
      const int left = cx - (nameW + 8 + widthOf(g, level, SMALL)) / 2;
      text(g, m.buddy.name, left, floorY + 22, BOLD, C_BUDDY, textdatum_t::baseline_left);
      text(g, level, left + nameW + 8, floorY + 22, SMALL, C_SUB, textdatum_t::baseline_left);
    }
    const int barW = 104;
    g.fillSmoothRoundRect(cx - barW / 2, floorY + 31, barW, 6, 3, rgb(C_TRACK));
    const int fill = barW * m.buddy.progress / 100;
    if (fill >= 6) g.fillSmoothRoundRect(cx - barW / 2, floorY + 31, fill, 6, 3, rgb(C_BUDDY));
  } else {
    text(g, clock, cx, landscape ? 100 : 96, BOLD24, C_TEXT, textdatum_t::baseline_center);
  }

  const Today& t = m.today;
  const int x = landscape ? side + 10 : 12;
  const int right = W - 10;
  int y = landscape ? 48 : 187;
  const int pitch = landscape ? 23 : 22;
  char value[16];
  snprintf(value, sizeof(value), "%u", (unsigned)t.finished);
  drawStat(g, x, right, y, value, "finished", "done");
  fmtMinutes(t.worked, value, sizeof(value));
  drawStat(g, x, right, y += pitch, value, "worked", "work");
  fmtMinutes(t.longest, value, sizeof(value));
  drawStat(g, x, right, y += pitch, value, "longest run", "longest");
  fmtMinutes(t.waited, value, sizeof(value));
  drawStat(g, x, right, y += pitch, value, "kept waiting", "waiting");
  drawWeek(g, x, y + 12, right - x, landscape ? 32 : 40, m);
}

// ---------------------------------------------------------------------------
// Level up, asleep, starting
// ---------------------------------------------------------------------------

static void drawLevelUp(Gfx& g, int W, int H, const Model& m) {
  const bool landscape = W > H;
  drawConfetti(g, W, 0, H, m.ms);
  BuddyLook look = lookFor(m, Mood::Happy);
  if (m.buddy.unlocked) look.hat = (Hat)m.buddy.unlocked;
  const int cx = landscape ? (LARGE_PANEL ? 112 : 66) : W / 2;
  if (LARGE_PANEL) drawBuddy(g, cx, landscape ? 245 : 272, 142, look);
  else drawBuddy(g, cx, landscape ? 142 : 176, landscape ? 76 : 96, look);
  char line[32];
  const int tx = landscape ? (LARGE_PANEL ? 344 : 222) : W / 2;
  int y = LARGE_PANEL ? (landscape ? 148 : 350) : landscape ? 78 : 222;
  snprintf(line, sizeof(line), "LEVEL %u", (unsigned)m.buddy.level);
  text(g, line, tx, y, BOLD18, C_TEXT, textdatum_t::baseline_center);
  if (m.buddy.unlocked) {
    snprintf(line, sizeof(line), "got %s!", hatName((Hat)m.buddy.unlocked));
  } else {
    snprintf(line, sizeof(line), "well done, %s", m.buddy.name);
  }
  text(g, line, tx, y + 26, SMALL, C_BUDDY, textdatum_t::baseline_center);
}

// A wall charger supplies power but no clock. Keep time only after a real sync.
static void drawOffline(Gfx& g, int W, int H, const Model& m, bool asleep) {
  const bool wide = W > H;
  const int cx = wide ? W * 2 / 3 : W / 2;
  const int pipX = wide ? W / 5 : cx;
  const int size = LARGE_PANEL ? (wide ? 113 : 133) : (wide ? 65 : 83);
  const int floor = wide ? H / 2 + size / 2 : H / 2 - 18;
  const int y = wide ? H / 2 - (LARGE_PANEL ? 47 : 29) : H / 2 + (LARGE_PANEL ? 39 : 15);
  const int pitch = LARGE_PANEL ? 31 : 22;
  const auto center = textdatum_t::baseline_center;
  if (hasBuddy(m)) {
    if (asleep && m.buddy.hat == (uint8_t)Hat::Santa) drawSnow(g, W, H, m.ms);
    drawBuddy(g, pipX, floor, size, lookFor(m, asleep ? Mood::Asleep : Mood::Calm));
  } else {
    text(g, "PIPNIK", pipX, floor - size / 2, BOLD12, C_BUDDY, center);
  }
  if (m.everSynced) {
    char clock[8];
    fmtClock(m, clock, sizeof(clock), nullptr, 0);
    text(g, clock, pipX, wide ? H - 15 : (LARGE_PANEL ? 37 : 24), BOLD, C_SUB, center);
  }
  text(g, "Offline", cx, y, LARGE_PANEL ? BOLD18 : BOLD12, C_TEXT, center);
  text(g, "Connect to a Mac", cx, y + pitch + 4, SMALL, 0xC3CFEA, center);
  text(g, "running Pipnik", cx, y + 2 * pitch + 4, SMALL, 0xC3CFEA, center);
  const int hint = wide ? H - (LARGE_PANEL ? 53 : 18) : H - (LARGE_PANEL ? 48 : 26);
  const char* action = LARGE_PANEL ? (asleep ? "Tap to wake" : "Tap for Tower")
                                  : (asleep ? "Press to wake" : "Press for Tower");
  text(g, action, cx, hint, LARGE_PANEL ? BOLD : TINY, 0x80E9CD, center);
  for (int i = -1; i <= 1; ++i) {
    const bool lit = (m.ms / 420) % 3 == (uint32_t)(i + 1);
    g.fillCircle(cx + 12 * i, hint - (LARGE_PANEL ? 32 : 22), 2, rgb(lit ? 0x80E9CD : 0x435173));
  }
}

// ---------------------------------------------------------------------------
// Putting it on the panel
// ---------------------------------------------------------------------------

#ifdef PIPNIK_S3
int uiWidth() { return orientation & 1 ? PANEL_LONG : PANEL_SHORT; }
int uiHeight() { return orientation & 1 ? PANEL_SHORT : PANEL_LONG; }

void uiSetRotation(uint8_t rotation) {
  orientation = rotation & 3;
  frame.setBuffer(drawn, uiWidth(), uiHeight(), 16);
}

void uiInit(uint8_t rotation) {
#ifndef PIPNIK_SIM
  drawn = (uint16_t*)ps_malloc(PIXELS * sizeof(uint16_t));
  if (!drawn) abort();
  initHosyond();
#endif
  uiSetRotation(rotation);
}

void uiSetBrightness(uint8_t level) {
#ifdef PIPNIK_SIM
  brightness = level;
#else
  ledcWrite(pins::LCD_BL, level);
#endif
}

// Transfers finish before the next frame, so screenshots can use the sprite directly.
static void sendFrame() {
#ifndef PIPNIK_SIM
  sendHosyond(drawn, orientation);
#endif
}
#else
// Both start out black.
static void setUp(uint8_t rotation) {
  lcd.setRotation(rotation & 3);
  lcd.fillScreen(rgb(C_BG));
  memset(onPanel, 0, sizeof(onPanel));
  frame.setBuffer(drawn, lcd.width(), lcd.height(), 16);
}

static bool sameWords(const uint16_t* a, const uint16_t* b, int n) {
  const uint32_t* x = (const uint32_t*)a;
  const uint32_t* y = (const uint32_t*)b;
  while (n > 0 && *x == *y) x++, y++, n--;
  return n == 0;
}

// Sends the finished frame to the panel. That takes 22 ms for all of it, so it goes by itself
// while the next frame is being drawn, out of `onPanel`, which stays as it is until then.
// Rows above and below everything that has changed are left out.
static void sendFrame() {
  lcd.waitDMA();
  const int W = frame.width();
  const int H = frame.height();
  int from = 0;
  int to = H;
  while (from < H && sameWords(onPanel + from * W, drawn + from * W, W / 2)) from++;
  while (to > from && sameWords(onPanel + (to - 1) * W, drawn + (to - 1) * W, W / 2)) to--;
  // Now and then send everything, so that nothing that went wrong on the way stays wrong.
  static uint8_t turn = 0;
  if (++turn == 0) from = 0, to = H;
  if (from == to) return;
  memcpy(onPanel + from * W, drawn + from * W, (to - from) * W * sizeof(uint16_t));
  lcd.pushImageDMA(0, from, W, to - from, (const lgfx::swap565_t*)(onPanel + from * W));
}

void uiInit(uint8_t rotation) {
  lcd.init();
  lcd.setBrightness(0);
  lcd.startWrite();  // for good: ending it would wait until everything has been sent
  setUp(rotation);
}

void uiSetRotation(uint8_t rotation) { setUp(rotation); }
void uiSetBrightness(uint8_t level) { lcd.setBrightness(level); }
int uiWidth() { return lcd.width(); }
int uiHeight() { return lcd.height(); }
#endif

void uiDraw(const Model& m) {
  // Draw off-screen and send the finished frame, so that the display never flickers.
  Gfx& g = frame;
  const int W = g.width();
  const int H = g.height();

  const Screen page = screenFor(m);
  if (LARGE_PANEL && page != Screen::Asleep && page != Screen::Tower &&
      page != Screen::Parked && !(page == Screen::Work && m.ship)) {
    static const uint32_t night[] = {0x19244B, 0x0E1530, 0x070B19};
    gradient(g, night, 3);
    if (page != Screen::Usage) {
      for (int i = 0; i < 80; ++i) {
        const uint32_t star = scramble(i + 23);
        g.drawPixel(star % W, (star >> 12) % H, rgb(i % 4 ? 0x384677 : 0x697BA5));
      }
    }
  } else {
    g.fillScreen(rgb(C_BG));
  }
  switch (page) {
    case Screen::Boot: drawOffline(g, W, H, m, false); break;
    case Screen::Asleep: drawOffline(g, W, H, m, true); break;
    case Screen::Ask: drawAsk(g, W, H, m); break;
    case Screen::LevelUp: drawLevelUp(g, W, H, m); break;
    case Screen::Work: m.ship ? drawFlight(g, W, H, m) : drawWork(g, W, H, m); break;
    case Screen::Parked: drawParked(g, W, H, m); break;
    case Screen::Usage: drawUsage(g, W, H, m); break;
    case Screen::Today: drawToday(g, W, H, m); break;
    case Screen::Badges: drawBadges(g, W, H, m); break;
    case Screen::NewBadge: drawNewBadge(g, W, H, m); break;
    case Screen::Party: drawParty(g, W, H, m); break;
    case Screen::Oracle: drawOracle(g, W, H, m); break;
    case Screen::Tower: drawTower(g, W, H, m); break;
  }
  // A page opened with the button closes by itself; a line along the edge runs down.
  const bool playing = m.page == Page::Tower && m.tower.playing() && !m.tower.paused();
  if (m.pageUntil && m.page != Page::Home && screenFor(m) != Screen::Ask && !playing) {
    g.fillRect(0, H - 2, (int)((uint64_t)W * (m.pageUntil - m.ms) / pageLasts(m.page)), 2, rgb(C_DIM));
  }
  if (m.toastUntil && m.toast[0]) {
    const lgfx::IFont* font = widthOf(g, m.toast, SMALL) + 24 <= W - 4 ? SMALL : TINY;
    const int w = widthOf(g, m.toast, font) + 24;
    const Screen screen = screenFor(m);
    const bool aboard = screen == Screen::Parked || (screen == Screen::Work && m.ship);
    const int y = aboard ? 8 : screen == Screen::Usage && hasBuddy(m) ? 2 : H - 38;  // clear of the companion
    g.fillSmoothRoundRect((W - w) / 2, y, w, 28, 14, rgb(C_TEXT));
    text(g, m.toast, W / 2, y + 14, font, C_BG, textdatum_t::middle_center);
  }

  sendFrame();
}

// Read the LCD on the C6 and the last submitted frame on the S3.
void uiDumpScreenshot(Stream& out) {
  const int w = uiWidth();
  const int h = uiHeight();
  out.printf("SHOT %d %d\n", w, h);
  static const char HEX_DIGITS[] = "0123456789abcdef";
  static uint16_t pixels[PANEL_LONG];
  static char row[PANEL_LONG * 4 + 2];
  for (int y = 0; y < h; y++) {
#ifdef PIPNIK_S3
    for (int x = 0; x < w; x++) pixels[x] = __builtin_bswap16(drawn[y * w + x]);
#else
    lcd.readRect(0, y, w, 1, (lgfx::rgb565_t*)pixels);
#endif
    char* p = row;
    for (int x = 0; x < w; x++) {
      const uint16_t c = pixels[x];
      *p++ = HEX_DIGITS[(c >> 12) & 0xF];
      *p++ = HEX_DIGITS[(c >> 8) & 0xF];
      *p++ = HEX_DIGITS[(c >> 4) & 0xF];
      *p++ = HEX_DIGITS[c & 0xF];
    }
    *p++ = '\n';
    out.write((const uint8_t*)row, p - row);
    out.flush();
  }
  out.println("END");
}

#ifdef PIPNIK_SIM
#ifdef PIPNIK_S3
const uint16_t* uiPixels() { return drawn; }
uint8_t uiBrightness() { return brightness; }
#else
const uint16_t* uiPixels() { return onPanel; }
uint8_t uiBrightness() { return lcd.brightness; }
#endif
#endif
