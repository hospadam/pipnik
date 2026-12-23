#include "tower.h"

#include <math.h>

void Tower::enter(Phase phase) {
  phase_ = phase;
  since_ = clock_;
}

void Tower::showTitle() {
  floors_ = row_ = bestRow_ = 0;
  paused_ = record_ = false;
  width_ = WIDEST;
  kept_[0] = {0, WIDEST};
  falling_ = scrap_ = Floor{};
  enter(Phase::Title);
}

void Tower::play() {
  showTitle();
  swing_ = 0;
  enter(Phase::Carry);
}

void Tower::pause() {
  if (playing()) paused_ = true;
}

// It flies faster the higher the tower gets.
float Tower::lapsPerMs() const {
  const float speed = playing() ? 62 + 3.0f * floors_ : 40;  // pixels per second
  return (speed < 170 ? speed : 170) / (4 * REACH * 1000);
}

float Tower::flightAt(float swing) {
  swing -= floorf(swing);
  return swing < 0.5f ? REACH * (4 * swing - 1) : REACH * (3 - 4 * swing);
}

void Tower::advance(uint32_t ms) {
  if (paused_) return;
  clock_ += ms;
  swing_ += ms * lapsPerMs();
  swing_ -= floorf(swing_);
  if (phase_ == Phase::Fall && age() >= FALL_MS) land();
  if (phase_ == Phase::Land && age() >= LAND_MS) enter(Phase::Carry);
}

void Tower::drop(uint32_t late) {
  if (phase_ != Phase::Carry || paused_) return;
  if (late > age()) late = age();
  falling_ = {flightAt(swing_ - late * lapsPerMs()), width_};
  enter(Phase::Fall);
}

void Tower::land() {
  const Floor below = floor(floors_);
  const float off = falling_.x - below.x;
  const float over = fabsf(off);
  if (over > below.w - 1) {
    scrap_ = Floor{};
    enter(Phase::Over);
    return;
  }
  Floor landed = {below.x, below.w};
  if (over <= CLOSE) {
    row_++;
    if (row_ > bestRow_) bestRow_ = row_;
    if (row_ >= GROWS_AFTER) landed.w = fminf(WIDEST, landed.w + 6);
    scrap_ = Floor{};
  } else {
    row_ = 0;
    landed.w -= over;
    landed.x += off / 2;
    scrap_ = {below.x + copysignf(below.w / 2, off) + off / 2, over};
  }
  floors_++;
  kept_[floors_ % KEPT] = landed;
  width_ = landed.w;
  if (floors_ > best_ && floors_ <= 255) {
    best_ = (uint8_t)floors_;
    record_ = true;
  }
  enter(Phase::Land);
}
