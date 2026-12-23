// The badges' names and pictures. host/badges.py decides when one has been earned.
#pragma once

#include "draw.h"

struct BadgeInfo {
  const char* name;
  const char* how[2];  // what it takes, on up to two lines
  uint32_t color;
};

constexpr int BADGES = 12;
extern const BadgeInfo BADGE_INFO[BADGES];  // in the order of host/badges.py

// Draws the badge as a medal with a radius of `r`, grey if it has not been earned.
void drawBadge(Gfx& g, float cx, float cy, float r, int number, bool earned);
