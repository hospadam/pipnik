#include "app.h"

#include <ctype.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "ui.h"

static const char* FW_VERSION = "1.0.0";
static const uint8_t STEPS[] = {255, 110, 30, 0};  // brightness: full, medium, low, off
static const char* STEP_NAMES[] = {"bright", "medium", "low", ""};
static const uint8_t DIM_LEVEL = 18;
static const uint32_t FADE_MS = 500;  // from dark to full brightness

static void copyText(char* out, size_t size, const char* text) {
  strncpy(out, text, size - 1);
  out[size - 1] = '\0';
}

void App::begin(const Saved& saved, uint32_t ms) {
  rotation_ = saved.rotation & 3;
  brightness_ = saved.brightness % sizeof(STEPS);
  if (STEPS[brightness_] == 0) brightness_ = 0;  // never start with the screen off
  m_.buddy.shown = saved.companion;
  m_.tower = Tower(saved.best);
  m_.ms = m_.quietSince = lightMs_ = tickMs_ = ms;
  m_.flightMs = ms - LIFT_MS;
  m_.stopMs = ms - HELLO_MS;
  uiInit(rotation_);
  look_ = saved.look;
  boardShip();
  board_.setLed({0, 0, 0});
}

// A point `duration` from now for one of the model's "Until" fields; never 0.
uint32_t App::until(uint32_t duration) const {
  const uint32_t t = m_.ms + duration;
  return t ? t : 1;
}

void App::tick(uint32_t ms, uint32_t uptime, bool buttonDown, uint32_t downMs) {
  const uint32_t passed = ms - tickMs_;
  m_.ms = tickMs_ = ms;
  uptime_ = uptime;
  const Screen before = screenFor(m_);
  if (m_.everSynced) {
    m_.now = (uint32_t)(epochOffset_ + uptime);
    noticeResets(m_.now);
    steer();
  }
  if (m_.linkUp && ms - lastHostMs_ >= LINK_TIMEOUT_MS) {
    m_.linkUp = false;
    m_.quietSince = ms;
    if (m_.page != Page::Tower) openPage(Page::Home);
    m_.nJobs = m_.moreJobs = 0;
    for (auto& p : m_.prov) p.running = p.ready = 0;
    m_.ask.active = false;
    m_.doneUntil = m_.cheerUntil = 0;
    dirty_ = true;
  }
  const bool showingBadge = m_.badgeUntil;
  for (uint32_t* t : {&m_.pageUntil, &m_.awakeUntil, &m_.cheerUntil, &m_.doneUntil, &m_.levelUpUntil,
                      &m_.badgeUntil, &m_.partyUntil, &m_.toastUntil, &m_.greetUntil}) {
    if (*t && (int32_t)(ms - *t) >= 0) {
      *t = 0;
      dirty_ = true;
    }
  }
  if (!m_.pageUntil) m_.page = Page::Home;
  if (showingBadge && !m_.badgeUntil) badgeSeen();
  const bool inGame = m_.page == Page::Tower && m_.tower.playing();
  showNews();
  const Press p = button_.update(buttonDown, ms);
  if (screenFor(m_) == Screen::Tower) {
    m_.tower.advance(passed);
    pressInGame(p, button_.wentDown(), ms - downMs);
  } else {
    if (inGame) {
      m_.tower.pause();
      m_.pageUntil = until(PAGE_MS);  // it will be there when this is over
    }
    press(p);
  }
  const bool gameOn = m_.page == Page::Tower && m_.tower.playing();
  if (gameWasOn_ && !gameOn) gameEnded();
  gameWasOn_ = gameOn;
  if (screenFor(m_) != before) dirty_ = true;
  updateLight();
  updateLed();
}

// A new level or badge waits for someone to be there to see it, and for its turn.
void App::showNews() {
  if (m_.linkUp && m_.ask.active) {
    // Whatever was being shown will start over.
    if (m_.partyUntil) m_.partyUntil = until(PARTY_MS);
    if (m_.levelUpUntil) levelUpDue_ = true;
    if (m_.badgeUntil) announced_ = -1;
    m_.levelUpUntil = m_.badgeUntil = 0;
    return;
  }
  const Tower& game = m_.tower;
  const bool inGame = m_.page == Page::Tower && game.phase() != Tower::Phase::Title &&
                      !(game.phase() == Tower::Phase::Over && game.age() > 4000);
  if (inGame || m_.away || m_.toastUntil || m_.partyUntil || m_.levelUpUntil || m_.badgeUntil) return;
  if (levelUpDue_) {
    levelUpDue_ = false;
    m_.levelUpUntil = until(LEVEL_UP_MS);
  } else if (m_.linkUp && m_.badges.news >= 0 && m_.badges.news != announced_) {
    announced_ = m_.badges.news;
    m_.badgeUntil = until(BADGE_MS);
  }
}

// The Mac keeps offering a badge until it hears that it has been shown.
void App::badgeSeen() {
  board_.mac().printf("{\"ev\":\"badge\",\"n\":%d}\n", announced_);
}

bool App::drawDue() const { return dirty_ || m_.ms - drawnMs_ >= frameInterval(m_); }

void App::draw() {
  drawnMs_ = m_.ms;
  dirty_ = false;
  uiDraw(m_);
}

// ---------------------------------------------------------------------------
// Button
// ---------------------------------------------------------------------------

void App::press(Press p) {
  if (p == Press::None) return;
  const bool sleeping = screenFor(m_) == Screen::Asleep;
  const bool dark = STEPS[brightness_] == 0;
  m_.awakeUntil = until(PAGE_MS);
  dirty_ = true;
  if (p == Press::Hold) {
    setRotation(rotation_ + (m_.cased ? 2 : 1));  // it cannot lie on its side in the case
  } else if (dark) {
    setBrightness(0);  // any tap brings a switched-off screen back
  } else if (sleeping) {
    return;  // the first tap only wakes the display
  } else if (p == Press::DoubleTap && screenFor(m_) == Screen::Today && m_.buddy.shown && m_.linkUp) {
    // The Mac knows which coats there are to choose from.
    board_.mac().println("{\"ev\":\"coat\"}");
    m_.pageUntil = until(PAGE_MS);
  } else if (p == Press::DoubleTap && screenFor(m_) == Screen::Oracle) {
    m_.oracle.ask(m_.ms);
    m_.pageUntil = until(PAGE_MS);
  } else if (p == Press::DoubleTap) {
    setBrightness(brightness_ + 1);
  } else {
    tap();
  }
}

void App::tap() {
  const Screen screen = screenFor(m_);
  if (screen == Screen::Ask) {
    // The Mac brings the agent's app to the front and answers with a toast.
    board_.mac().println("{\"ev\":\"open\"}");
  } else if (screen == Screen::Party) {
    m_.partyUntil = 0;
  } else if (screen == Screen::LevelUp) {
    m_.levelUpUntil = 0;
  } else if (screen == Screen::NewBadge) {
    m_.badgeUntil = 0;
    badgeSeen();
  } else {
    openPage(pageAfterTap(m_));
  }
}

void App::openPage(Page page) {
  m_.page = page;
  m_.pageUntil = page == Page::Home ? 0 : until(pageLasts(page));
  if (page == Page::Tower) m_.tower.showTitle();
  if (page == Page::Oracle) m_.oracle.clear();
}

// ---------------------------------------------------------------------------
// The game
// ---------------------------------------------------------------------------

void App::gameEnded() {
  const Tower& game = m_.tower;
  if (game.record()) board_.save("best", game.best());
  board_.mac().printf("{\"ev\":\"tower\",\"n\":%d,\"row\":%d}\n", game.floors(), game.bestRow());
  if (m_.page == Page::Tower) m_.pageUntil = until(PAGE_MS);
}

// On its first page the button works as it does everywhere, except that a double tap starts
// the game. From then on it counts as soon as it goes down.
void App::pressInGame(Press p, bool down, uint32_t late) {
  Tower& game = m_.tower;
  if (game.phase() == Tower::Phase::Title && p != Press::DoubleTap) return press(p);
  if (p == Press::Hold) return openPage(Page::Home);
  if (!down) return;
  m_.awakeUntil = m_.pageUntil = until(PAGE_MS);
  dirty_ = true;
  if (game.paused()) {
    game.resume();
  } else if (game.playing()) {
    game.drop(late);
  } else if (game.phase() == Tower::Phase::Title || game.age() >= Tower::REST_MS) {
    game.play();
  }
}

void App::setRotation(uint8_t r) {
  rotation_ = r & 3;
  uiSetRotation(rotation_);
  board_.save("rot", rotation_);
  boardShip();
  dirty_ = true;
}

// What the Mac has been told to make of the meter: 1 for the inside of a rocket rather than plain
// screens, plus 2 while it is in the case.
void App::setLook(uint8_t look) {
  if (look != look_) board_.save("look", look);
  look_ = look;
  boardShip();
}

// The rocket stands upright, and is nothing without its crew.
void App::boardShip() {
  m_.cased = look_ & 2;
  m_.ship = (look_ & 1) && m_.buddy.shown && uiHeight() > uiWidth();
}

void App::setBrightness(uint8_t step) {
  brightness_ = step % sizeof(STEPS);
  board_.save("bl", brightness_);
  if (STEPS[brightness_]) toast(STEP_NAMES[brightness_]);
}

void App::toast(const char* text, uint32_t duration) {
  copyText(m_.toast, sizeof(m_.toast), text);
  m_.toastUntil = until(duration);
  dirty_ = true;
}

// Announces that a limit has been reset, if so much of it had been used that you may have
// been waiting for that.
void App::noticeResets(uint32_t now) {
  if (resetsNoticed_ && m_.linkUp) {
    for (const Provider& p : m_.prov) {
      for (int i = 0; i < p.nWin; i++) {
        const Window& w = p.win[i];
        if (w.used < WARN_PCT || w.resetsAt <= resetsNoticed_ || w.resetsAt > now) continue;
        char text[sizeof(m_.toast)];
        snprintf(text, sizeof(text), "%s %s reset", p.name, w.label);
        toast(text, NEWS_MS);
        m_.cheerUntil = until(CHEER_MS);
      }
    }
  }
  resetsNoticed_ = now;
}

// ---------------------------------------------------------------------------
// Backlight and LED
// ---------------------------------------------------------------------------

void App::updateLight() {
  const uint8_t full = STEPS[brightness_];
  const Light want = lightFor(m_);
  const float target = want == Light::Off ? 0 : want == Light::Dim && full > DIM_LEVEL ? DIM_LEVEL : full;
  const float step = (m_.ms - lightMs_) * 255.0f / FADE_MS;
  lightMs_ = m_.ms;
  light_ = fabsf(target - light_) <= step ? target : light_ + (target > light_ ? step : -step);
  const int level = (int)lroundf(light_);
  if (level != shownLight_) {
    shownLight_ = level;
    uiSetBrightness((uint8_t)level);
  }
}

void App::updateLed() {
  // A screen that has been switched off, by hand or for the night, means no light at all.
  const bool dark = STEPS[brightness_] == 0 || lightFor(m_) == Light::Off;
  const Led led = dark ? Led{0, 0, 0} : ledFor(m_);
  if (led.r != shownLed_.r || led.g != shownLed_.g || led.b != shownLed_.b) {
    shownLed_ = led;
    board_.setLed(led);
  }
}

// ---------------------------------------------------------------------------
// Messages from the Mac
// ---------------------------------------------------------------------------

void App::handleLine(const char* line) {
  if (line[0] != '{') return;
  JsonDocument doc;
  if (deserializeJson(doc, line)) return;

  const char* cmd = doc["cmd"] | "";
  if (!*cmd) {
    applyUpdate(doc);
  } else if (!strcmp(cmd, "hello")) {
    sayHello(doc["id"] | 0u);
  } else if (!strcmp(cmd, "shot")) {
    draw();  // include anything received just before this command
    uiDumpScreenshot(board_.mac());
  } else if (!strcmp(cmd, "rot")) {
    setRotation(doc["v"] | 0);
  } else if (!strcmp(cmd, "bl")) {
    setBrightness(doc["v"] | 0);
  } else if (!strcmp(cmd, "best")) {
    m_.tower.setBest(doc["v"] | 0);
    board_.save("best", m_.tower.best());
  } else if (!strcmp(cmd, "fresh")) {
    // What follows may come from elsewhere, so nothing in it is news just for being different.
    totalsKnown_ = false;
    announced_ = -1;
    m_.badgeUntil = 0;
    if (doc["home"] | false) openPage(Page::Home);  // for a demo: its presses start from there
  } else if (!strcmp(cmd, "toast")) {
    toast(doc["v"] | "");
  } else if (!strcmp(cmd, "party")) {
    copyText(m_.party, sizeof(m_.party), doc["v"] | "");
    m_.partyUntil = until(PARTY_MS);
    dirty_ = true;
  } else if (!strcmp(cmd, "greet")) {  // someone is back at the Mac
    m_.greetUntil = until(GREET_MS);
    dirty_ = true;
    const unsigned finished = doc["n"] | 0u;
    if (finished) {
      char text[sizeof(m_.toast)];
      snprintf(text, sizeof(text), "%u done while away", finished);
      toast(text, NEWS_MS);
    }
  } else if (!strcmp(cmd, "press")) {  // as if the button had been used
    const char* kind = doc["v"] | "tap";
    const Press p = !strcmp(kind, "hold") ? Press::Hold : !strcmp(kind, "double") ? Press::DoubleTap : Press::Tap;
    if (screenFor(m_) == Screen::Tower) {
      pressInGame(p, p != Press::Hold, 0);
    } else {
      press(p);
    }
  }
}

// `id` echoes the request's id. Lines are handled in order, so a reply carrying the Mac's
// id proves that everything it sent before that request has been handled too.
void App::sayHello(uint32_t id) {
  JsonDocument doc;
  doc["dev"] = "pipnik";
  doc["fw"] = FW_VERSION;
  doc["id"] = id;
  doc["rot"] = rotation_;
  doc["bl"] = brightness_;
  doc["best"] = m_.tower.best();
  doc["w"] = uiWidth();
  doc["h"] = uiHeight();
  doc["screen"] = screenName(screenFor(m_));
  if (m_.toastUntil) doc["toast"] = m_.toast;
  if (m_.ship && flying(m_)) doc["stop"] = m_.stop;
  doc["light"] = shownLight_;
  for (uint8_t part : {shownLed_.r, shownLed_.g, shownLed_.b}) doc["led"].add(part);
  if (m_.page == Page::Tower) {
    const Tower& game = m_.tower;
    JsonObject out = doc["tower"].to<JsonObject>();
    out["phase"] = (int)game.phase();
    out["floors"] = game.floors();
    out["row"] = game.row();
    out["w"] = game.carried().w;
    out["off"] = game.carried().x - game.floor(game.floors()).x;  // from right above the tower
    out["paused"] = game.paused();
  }
  if (m_.page == Page::Oracle && m_.oracle.knows(m_.ms)) doc["says"] = m_.oracle.answer();
  board_.addStatus(doc.as<JsonObject>());
  char out[512];
  serializeJson(doc, out);
  board_.mac().println(out);
}

// Takes the rocket to the next planet when it is time.
void App::steer() {
  const uint8_t stop = stopFor(m_);
  if (totalRunning(m_) == 0 || stop == m_.stop) return;
  m_.stop = stop;
  // The one that comes into view on the way up, or with the first update, was there already.
  const bool jumps = totalsKnown_ && m_.ms - m_.flightMs >= LIFT_MS;
  m_.stopMs = jumps ? m_.ms : m_.ms - HELLO_MS;
}

void App::applyUpdate(const JsonDocument& doc) {
  const uint32_t t = doc["t"] | 0u;
  if (t == 0) return;
  if (!m_.linkUp && m_.page == Page::Tower && !m_.tower.playing()) openPage(Page::Home);
  const bool wasWorking = screenFor(m_) == Screen::Work;
  const bool flew = totalRunning(m_) > 0;
  if (m_.everSynced) noticeResets(t);  // before the old numbers are gone
  epochOffset_ = (int64_t)t - (int64_t)uptime_;
  lastHostMs_ = m_.ms;
  m_.now = t;
  m_.everSynced = m_.linkUp = true;
  m_.utcOffset = doc["z"] | 0;
  m_.clock24 = (doc["c"] | 12) == 24;
  m_.away = (doc["w"] | 0) >= 1;
  m_.longGone = (doc["w"] | 0) >= 2;

  int n = 0;
  for (JsonObjectConst o : doc["p"].as<JsonArrayConst>()) {
    if (n >= MAX_PROVIDERS) break;
    Provider& p = m_.prov[n++];
    p = Provider{};
    p.present = true;
    copyText(p.name, sizeof(p.name), o["n"] | "?");
    for (char* c = p.name; *c; c++) *c = toupper((unsigned char)*c);
    copyText(p.plan, sizeof(p.plan), o["pl"] | "");
    copyText(p.status, sizeof(p.status), o["st"] | "");
    const char* hex = o["c"] | "";
    p.color = *hex ? (uint32_t)strtoul(hex, nullptr, 16) : 0xFFFFFF;
    p.fetchedAt = o["ts"] | 0u;
    p.running = o["a"] | 0;
    p.ready = o["f"] | 0;
    for (JsonObjectConst w : o["w"].as<JsonArrayConst>()) {
      if (p.nWin >= MAX_WINDOWS) break;
      Window& win = p.win[p.nWin++];
      copyText(win.label, sizeof(win.label), w["l"] | "");
      win.used = w["u"] | 0.0f;
      win.resetsAt = w["r"] | 0u;
      win.durMin = w["d"] | 0u;
      win.outAt = w["o"] | 0u;
    }
  }
  for (; n < MAX_PROVIDERS; n++) m_.prov[n] = Provider{};

  m_.ask = Ask{};
  JsonObjectConst q = doc["q"];
  if (!q.isNull()) {
    m_.ask.active = true;
    m_.ask.prov = (q["p"] | 0u) % MAX_PROVIDERS;
    copyText(m_.ask.project, sizeof(m_.ask.project), q["j"] | "");
    copyText(m_.ask.why, sizeof(m_.ask.why), q["y"] | "");
    m_.ask.since = q["s"] | 0u;
    m_.ask.more = q["m"] | 0;
    copyText(m_.ask.app, sizeof(m_.ask.app), q["o"] | "");
  }

  m_.nJobs = 0;
  for (JsonObjectConst o : doc["g"].as<JsonArrayConst>()) {
    if (m_.nJobs >= MAX_JOBS) break;
    Job& job = m_.jobs[m_.nJobs++];
    job.prov = (o["p"] | 0u) % MAX_PROVIDERS;
    job.ready = (o["f"] | 0) != 0;
    job.count = o["n"] | 1;
    job.since = o["s"] | 0u;
    copyText(job.project, sizeof(job.project), o["j"] | "");
  }
  m_.moreJobs = doc["gm"] | 0;

  JsonObjectConst b = doc["b"];
  const bool shown = !b.isNull();
  if (shown != m_.buddy.shown) board_.save("pal", shown);
  m_.buddy.shown = shown;
  copyText(m_.buddy.name, sizeof(m_.buddy.name), b["n"] | "");
  m_.buddy.level = b["l"] | 0;
  m_.buddy.progress = b["x"] | 0;
  m_.buddy.hat = b["h"] | 0;
  m_.buddy.unlocked = b["u"] | 0;
  m_.buddy.coat = b["c"] | 0;
  setLook(doc["k"] | 0);

  JsonObjectConst a = doc["a"];
  m_.badges.earned = a["m"] | 0;
  m_.badges.news = a["n"] | -1;
  m_.badges.coat = a["k"] | -1;
  if (m_.badges.news != announced_) {
    m_.badgeUntil = 0;
  } else if (m_.badges.news >= 0 && !m_.badgeUntil) {
    badgeSeen();  // the Mac must have missed that
  }

  JsonObjectConst y = doc["y"];
  m_.today.finished = y["f"] | 0;
  m_.today.worked = y["w"] | 0;
  m_.today.waited = y["a"] | 0;
  m_.today.longest = y["m"] | 0;
  for (int i = 0; i < WEEK_DAYS; i++) m_.today.week[i] = y["d"][i] | 0;
  m_.today.streak = y["s"] | 0;

  const uint32_t finished = doc["e"] | 0u;
  if (totalsKnown_ && finished > m_.finished) {
    m_.cheerUntil = until(CHEER_MS);
    if (wasWorking && totalRunning(m_) == 0) m_.doneUntil = until(DONE_MS);
    if (level_ && m_.buddy.level > level_) levelUpDue_ = true;
  }
  if (totalRunning(m_) > 0) m_.doneUntil = 0;
  if (flew != totalRunning(m_) > 0) {
    const uint32_t since = m_.ms - m_.flightMs;  // it may turn round half way
    m_.flightMs = m_.ms - (totalsKnown_ && since < LIFT_MS ? LIFT_MS - since : totalsKnown_ ? 0 : LIFT_MS);
  }
  steer();
  totalsKnown_ = true;
  m_.finished = finished;
  level_ = m_.buddy.level;
  dirty_ = true;
}
