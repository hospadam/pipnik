// The companion: a small robot cat, drawn from simple shapes so that it can be any size.
#pragma once

#include "draw.h"

enum class Mood : uint8_t {
  Calm,    // looks around and blinks
  Walk,
  Work,    // behind a laptop
  Alert,   // waves for attention
  Happy,   // hops
  Tired,   // a limit is nearly used up
  Asleep,  // curled up
};

// Numbers are shared with host/companion.py.
enum class Hat : uint8_t { None, Bow, Headphones, Beanie, Wizard, Crown, Santa, Party, Propeller };

struct BuddyLook {
  Mood mood = Mood::Calm;
  Hat hat = Hat::None;
  uint8_t coat = 0;            // by its number in host/badges.py
  uint32_t ms = 0;             // clock for the animation
  uint32_t accent = C_BUDDY;   // Work: colour of the laptop's light
  uint8_t agents = 1;          // Work: how many there are to keep up with
  uint32_t background = C_BG;  // what it stands in front of
  int facing = 0;              // Walk: -1 to the left, 1 to the right
  float firefly = -1;          // Calm: how far along a visit from a firefly is, 0 to 1
  bool gazing = false;         // Calm: looks at something in particular...
  float gazeX = 0, gazeY = 0;  // ...in this direction, each -1 to 1
};

// Draws the companion standing at `floorY`, its middle at `cx` and its head `size` pixels
// wide. Without a hat it is about 1.2 times as tall as that.
void drawBuddy(Gfx& g, float cx, float floorY, int size, const BuddyLook& look);
// Its crystal ball, in front of a companion that has been drawn at the same place. While it is
// `gazing`, its paws are around the ball. `accent` is the light in there.
void drawCrystalBall(Gfx& g, float cx, float floorY, int size, const BuddyLook& look);

const char* hatName(Hat hat);
const char* coatName(uint8_t coat);
