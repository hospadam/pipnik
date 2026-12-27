// What the files that draw the screens share. The rest of the program uses ui.h.
#pragma once

#include "geometry.h"
#include "buddy.h"
#include "draw.h"
#include "model.h"

static constexpr const lgfx::IFont* TINY = &fonts::Font2;
static constexpr const lgfx::IFont* SMALL = &fonts::FreeSans9pt7b;
static constexpr const lgfx::IFont* BOLD = &fonts::FreeSansBold9pt7b;
static constexpr const lgfx::IFont* BOLD12 = &fonts::FreeSansBold12pt7b;
static constexpr const lgfx::IFont* BOLD18 = &fonts::FreeSansBold18pt7b;
static constexpr const lgfx::IFont* BOLD24 = &fonts::FreeSansBold24pt7b;

constexpr uint32_t C_FINISHED = 0x34C759;
constexpr uint32_t STALE_SECS = 600;       // after this, show how old the numbers are
constexpr uint32_t SOON_SECS = 6 * 3600;

// Two things that share one spot each get it for a few seconds at a time.
bool takeTurns(const Model& m);
// Time until something. `brief` keeps only the largest unit, for tight spaces.
void fmtCountdown(int32_t secs, char* out, size_t n, bool brief);
void fmtAge(uint32_t secs, char* out, size_t n);                        // "3h ago"
void fmtRunsOut(const Window& w, uint32_t now, char* out, size_t n);    // "out in 3d"
// How long an agent has been running, in as few characters as possible.
void fmtElapsed(uint32_t secs, char* out, size_t n);
// Whether it is the turn of a warning that something in this gauge will soon run out, and what that
// says. One that is days away can wait for the usage screen.
bool warnsSoon(const Gauge& gauge, const Model& m, char* out, size_t n);
int percentLeft(const Gauge& gauge, uint32_t now);

// Draws `s`, shortened with dots if it is wider than `maxW`.
void fitText(Gfx& g, const char* s, int x, int y, int maxW, const lgfx::IFont* font,
             uint32_t color, textdatum_t datum);

// Draws `s` from `x`, scrolling along slowly if it is wider than `w`.
void scrollText(Gfx& g, const char* s, int x, int y, int w, const lgfx::IFont* font, uint32_t color,
                uint32_t ms);
// Draws `s` around the given middle, on as many lines as it takes, `pitch` pixels apart.
void drawWrapped(Gfx& g, const char* s, int cx, int cy, int maxW, int pitch, const lgfx::IFont* font,
                 uint32_t color);
// The mark in front of a name: a dot, or a check while an agent there has finished and is
// ready for another prompt.
void drawMark(Gfx& g, int cx, int cy, bool ready, uint32_t color);

// Scraps of paper falling from `y0` to `y1`, fading in at the top.
void drawConfetti(Gfx& g, int W, int y0, int y1, uint32_t ms);

// Colours for confetti and fireworks.
constexpr uint32_t PARTY_COLORS[] = {0xFF6B9A, 0xFFD54A, 0x7DF9E0, 0x6C7BFF, 0xB79CFF, 0x34C759};

// Draws `s` around the given middle, as large as it fits, on two lines if it takes that.
void drawBanner(Gfx& g, const char* s, int cx, int cy, int maxW);

// The companion as it looks at present, in the given mood.
BuddyLook lookFor(const Model& m, Mood mood);
Mood restingMood(const Model& m);  // while there is nothing to do
uint32_t workColor(const Model& m);  // of the account at work; when both are, they take turns
// Something for it to say: one of the things that suit the moment, picked by `n`.
void remark(const Model& m, uint32_t n, char* out, size_t size);

void drawBadges(Gfx& g, int W, int H, const Model& m);
void drawFlight(Gfx& g, int W, int H, const Model& m);  // the inside of the rocket, under way...
void drawParked(Gfx& g, int W, int H, const Model& m);  // ...and on its pad
void drawNewBadge(Gfx& g, int W, int H, const Model& m);
void drawOracle(Gfx& g, int W, int H, const Model& m);
void drawParty(Gfx& g, int W, int H, const Model& m);
void drawTower(Gfx& g, int W, int H, const Model& m);
