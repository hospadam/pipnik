#include "model.h"

#include <stdlib.h>

#include "badges.h"

Screen screenFor(const Model& m) {
  if (m.linkUp && m.ask.active) return Screen::Ask;
  if (m.partyUntil) return Screen::Party;
  if (m.levelUpUntil) return Screen::LevelUp;
  if (m.badgeUntil) return Screen::NewBadge;
  if (m.page == Page::Today) return Screen::Today;
  if (m.page == Page::Usage) return Screen::Usage;
  if (m.page == Page::Badges) return Screen::Badges;
  if (m.page == Page::Tower) return Screen::Tower;
  if (m.page == Page::Oracle) return Screen::Oracle;
  if (!m.linkUp) {
    if (!m.awakeUntil && m.ms - m.quietSince >= SLEEP_AFTER_MS) return Screen::Asleep;
    return Screen::Boot;
  }
  if (m.linkUp && (totalRunning(m) > 0 || m.doneUntil || (m.ship && flying(m)))) return Screen::Work;
  return m.ship ? Screen::Parked : Screen::Usage;
}

const char* screenName(Screen s) {
  switch (s) {
    case Screen::Boot: return "boot";
    case Screen::Asleep: return "asleep";
    case Screen::Ask: return "ask";
    case Screen::Party: return "party";
    case Screen::LevelUp: return "levelup";
    case Screen::NewBadge: return "newbadge";
    case Screen::Work: return "work";
    case Screen::Parked: return "parked";
    case Screen::Usage: return "usage";
    case Screen::Today: return "today";
    case Screen::Badges: return "badges";
    case Screen::Tower: return "tower";
    case Screen::Oracle: return "oracle";
  }
  return "?";
}

Page pageAfterTap(const Model& m) {
  if (!m.linkUp) return m.page == Page::Tower ? Page::Home : Page::Tower;
  switch (screenFor(m)) {
    case Screen::Usage: return Page::Today;
    case Screen::Today: return m.buddy.shown ? Page::Badges : Page::Home;
    case Screen::Badges: return Page::Tower;
    case Screen::Tower: return Page::Oracle;
    case Screen::Oracle: return Page::Home;
    default: return Page::Usage;
  }
}

uint32_t pageLasts(Page page) { return page == Page::Badges ? BADGES * BADGE_TURN_MS : PAGE_MS; }

Light lightFor(const Model& m) {
  if (m.awakeUntil || (!m.linkUp && m.page == Page::Tower)) return Light::Full;
  if (!m.linkUp) {
    const uint32_t quiet = m.ms - m.quietSince;
    return quiet >= DARK_AFTER_MS ? Light::Off : quiet >= SLEEP_AFTER_MS ? Light::Dim : Light::Full;
  }
  if (m.longGone) return Light::Dim;  // do not light up the room all night
  const bool busy = totalRunning(m) > 0 || m.ask.active || m.cheerUntil || m.doneUntil ||
                    m.partyUntil || m.levelUpUntil || m.badgeUntil;
  return m.away && !busy ? Light::Dim : Light::Full;
}

// All the colours there are, one after the other.
static Led rainbow(uint32_t ms) {
  const uint32_t at = ms % 1200;
  const uint8_t in = at % 400 / 10, out = 40 - in;
  return at < 400 ? Led{out, in, 0} : at < 800 ? Led{0, out, in} : Led{in, 0, out};
}

// What comes out of a rocket with its engines on: an orange flicker, or a red one when there is
// hardly any fuel left. It burns brighter on the way up, and the more agents there are.
static Led exhaust(const Model& m, bool low) {
  // Three ripples that never fall in step look like a flame. In space it burns calmly, as it may
  // do so for hours.
  const bool lifting = m.ms - m.flightMs < LIFT_MS;
  int lick = 0;  // 0 to 300
  for (int period : {430, 710, 1130}) {
    if (lifting) period /= 3;
    lick += abs((int)(m.ms % period) * 200 / period - 100);
  }
  const int agents = totalRunning(m), most = 26 + 3 * (agents < 5 ? agents : 5);
  const int bright = most * (60 + lick * 40 / 300) / 100;
  if (lifting && agents) return {(uint8_t)(bright * 2), (uint8_t)bright, (uint8_t)(bright / 5)};
  return {(uint8_t)bright, (uint8_t)(low ? 0 : bright * 3 / 10), 0};
}

// In order of urgency: blue blinking while an agent needs input, faster after a while, a rainbow for a party, three
// green blinks when an agent finishes, the exhaust of a rocket under way, a slow red pulse from
// 90 %, steady dim amber from 75 %, and otherwise off.
static Led brightLedFor(const Model& m) {
  if (!m.linkUp) return {0, 0, 0};
  if (m.ask.active) {
    const uint32_t beat = waitsLong(m) ? 250 : 500;
    return {0, 0, (uint8_t)(m.ms / beat % 2 ? 0 : 60)};
  }
  if (m.partyUntil) return rainbow(m.ms);
  if (m.cheerUntil) {
    const uint32_t gone = CHEER_MS - (m.cheerUntil - m.ms);
    if (gone < 1500) return {0, (uint8_t)(gone % 500 < 250 ? 45 : 0), 0};
  }
  if (m.page == Page::Tower && m.tower.phase() == Tower::Phase::Land && m.tower.row() &&
      m.tower.age() < 120) {
    return {25, 25, 25};  // a flash for a perfect drop
  }
  const float used = fullest(m);
  if (m.ship && flying(m)) return exhaust(m, used >= CRIT_PCT);
  if (used >= CRIT_PCT) {
    const uint32_t phase = (m.ms % 1600) * 512 / 1600;
    const uint32_t rise = phase < 256 ? phase : 511 - phase;
    return {(uint8_t)(6 + rise * 34 / 255), 0, 0};
  }
  if (used >= WARN_PCT) return {14, 7, 0};
  return {0, 0, 0};
}

Led ledFor(const Model& m) {
  const Led led = brightLedFor(m);
  const int times = m.cased ? 4 : 1;  // the light has to get through the plastic
  auto part = [&](int v) { return (uint8_t)(v * times > 255 ? 255 : m.longGone ? v * times / 8 : v * times); };
  return {part(led.r), part(led.g), part(led.b)};
}

int totalRunning(const Model& m) {
  int n = 0;
  for (const Provider& p : m.prov) {
    if (p.present) n += p.running;
  }
  return n;
}

bool windowExpired(const Window& w, uint32_t now) { return w.resetsAt != 0 && now >= w.resetsAt; }

bool runsOut(const Window& w, uint32_t now) {
  return w.outAt != 0 && !windowExpired(w, now) && w.used < 100;
}

float usedOf(const Window& w, uint32_t now) {
  return windowExpired(w, now) || w.used < 0 ? 0 : w.used > 100 ? 100 : w.used;
}

static const Window* fullestOf(const Window* windows, int count, uint32_t now) {
  const Window* most = nullptr;
  for (int i = 0; i < count; i++) {
    if (!most || usedOf(windows[i], now) > usedOf(*most, now)) most = &windows[i];
  }
  return most;
}

float fullest(const Model& m) {
  float most = 0;
  for (const Provider& p : m.prov) {
    const Window* w = fullestOf(p.win, p.nWin, m.now);
    if (w && usedOf(*w, m.now) > most) most = usedOf(*w, m.now);
  }
  return most;
}

int gaugesFor(const Model& m, Gauge* out) {
  int n = 0;
  for (const Provider& p : m.prov) {
    if (p.present) out[n++] = {&p, p.name, p.win, p.nWin, fullestOf(p.win, p.nWin, m.now)};
  }
  const Provider* only = n == 1 ? out[0].account : nullptr;
  if (!only || only->nWin < 2) return n;
  for (n = 0; n < only->nWin; n++) {
    const Window* w = &only->win[n];
    out[n] = {only, w->label, w, 1, w};
  }
  return n;
}

uint8_t stopFor(const Model& m) {
  static const uint32_t MINUTES[] = {10, 30, 75, 130};
  uint32_t longest = 0;
  for (int i = 0; i < m.nJobs; i++) {
    const Job& job = m.jobs[i];
    if (!job.ready && job.since && m.now > job.since + longest) longest = m.now - job.since;
  }
  uint8_t stop = 0;
  while (stop < 4 && longest >= MINUTES[stop] * 60) stop++;
  return stop;
}

bool flying(const Model& m) { return totalRunning(m) > 0 || m.ms - m.flightMs < LIFT_MS; }

float altitude(const Model& m) {
  const uint32_t since = m.ms - m.flightMs;
  const float t = since >= LIFT_MS ? 1 : since / (float)LIFT_MS;
  const float gone = t * t * (3 - 2 * t);
  return totalRunning(m) > 0 ? gone : 1 - gone;
}

bool waitsLong(const Model& m) {
  return m.ask.active && m.ask.since && m.now >= m.ask.since + PATIENCE_SECS;
}

uint32_t frameInterval(const Model& m) {
  if (lightFor(m) == Light::Off) return 5000;
  if (lightFor(m) == Light::Dim) return 100;
  if (screenFor(m) == Screen::Tower) return 16;  // as often as it can
  // The usage screen only moves if the companion is on it or a page is counting down.
  if (screenFor(m) == Screen::Usage && !m.buddy.shown && !m.pageUntil && !m.toastUntil) return 1000;
  return 40;
}

static constexpr uint32_t DEBOUNCE_MS = 30;
static constexpr uint32_t DOUBLE_MS = 300;
static constexpr uint32_t HOLD_MS = 700;

Press Button::update(bool down, uint32_t ms) {
  wentDown_ = false;
  if (down != down_ && ms - changedMs_ > DEBOUNCE_MS) {
    down_ = wentDown_ = down;
    changedMs_ = ms;
    if (down && waiting_) {
      waiting_ = false;
      used_ = true;
      return Press::DoubleTap;
    }
    if (!down && !used_) {
      waiting_ = true;
      tapMs_ = ms;
    }
    if (!down) used_ = false;
  }
  if (down_ && !used_ && ms - changedMs_ >= HOLD_MS) {
    used_ = true;
    return Press::Hold;
  }
  if (waiting_ && !down_ && ms - tapMs_ >= DOUBLE_MS) {
    waiting_ = false;
    return Press::Tap;
  }
  return Press::None;
}
