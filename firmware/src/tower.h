// Tower: a small game for while the agents work. The companion flies from side to side with
// the next floor of a building, and the button drops it. Whatever sticks out breaks off, so
// the floor after that is narrower. These are the rules; ui_tower.cpp draws it.
#pragma once

#include <stdint.h>

struct Floor {
  float x = 0;  // its middle, in pixels from the middle of the screen
  float w = 0;
};

class Tower {
 public:
  enum class Phase : uint8_t {
    Title,
    Carry,  // the next floor is waiting to be dropped
    Fall,
    Land,   // it has, and the one after it appears
    Over,
  };

  static constexpr float WIDEST = 96;
  static constexpr float REACH = 62;  // how far the companion flies to either side
  static constexpr float CLOSE = 2.5f;  // this near counts as perfect
  static constexpr int GROWS_AFTER = 3;  // perfect ones in a row, and from then on floors grow
  static constexpr uint32_t FALL_MS = 170;
  static constexpr uint32_t LAND_MS = 220;
  static constexpr uint32_t REST_MS = 700;  // after the end, before a press starts again

  Tower() = default;
  explicit Tower(uint8_t best) : best_(best) {}

  void showTitle();
  void play();
  void drop(uint32_t late);     // the button went down that many milliseconds ago
  void advance(uint32_t ms);    // lets time pass
  void pause();                 // something else needs the screen
  void resume() { paused_ = false; }

  Phase phase() const { return phase_; }
  bool playing() const { return phase_ != Phase::Title && phase_ != Phase::Over; }
  bool paused() const { return paused_; }
  uint32_t clock() const { return clock_; }          // stands still during a pause
  uint32_t age() const { return clock_ - since_; }   // of the present phase
  int floors() const { return floors_; }             // on top of the ground floor
  const Floor& floor(int n) const { return kept_[n % KEPT]; }  // only the latest are known
  int oldest() const { return floors_ >= KEPT ? floors_ - KEPT + 1 : 0; }
  Floor carried() const { return {flightAt(swing_), width_}; }
  bool goingRight() const { return swing_ < 0.5f; }
  const Floor& falling() const { return falling_; }  // the one that was dropped last
  const Floor& scrap() const { return scrap_; }      // what broke off it
  int row() const { return row_; }                   // perfect ones in a row
  int bestRow() const { return bestRow_; }           // the most of those in this game
  uint8_t best() const { return best_; }
  void setBest(uint8_t best) { best_ = best; }
  bool record() const { return record_; }            // this game has set a new best

 private:
  static constexpr int KEPT = 32;  // more than fit on the screen

  void enter(Phase phase);
  void land();
  float lapsPerMs() const;
  static float flightAt(float swing);

  Phase phase_ = Phase::Title;
  bool paused_ = false;
  bool record_ = false;
  uint8_t best_ = 0;
  int floors_ = 0;
  int row_ = 0;
  int bestRow_ = 0;
  uint32_t clock_ = 0;
  uint32_t since_ = 0;
  float swing_ = 0;  // how far the companion is on its way there and back, 0 to 1
  float width_ = WIDEST;  // of the next floor
  Floor kept_[KEPT];
  Floor falling_;
  Floor scrap_;
};
