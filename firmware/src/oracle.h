// The companion's crystal ball: think of a question, press twice, and it has an answer.
#pragma once

#include <stdint.h>

class Oracle {
 public:
  static constexpr uint32_t GAZES_MS = 2000;  // into the ball, before it knows

  void ask(uint32_t ms);            // the moment is all that the answer depends on
  void clear() { asked_ = false; }  // back to waiting for a question
  bool asked() const { return asked_; }
  uint32_t age(uint32_t ms) const { return ms - askedMs_; }  // since the question
  bool knows(uint32_t ms) const { return asked_ && age(ms) >= GAZES_MS; }
  const char* answer() const;

 private:
  bool asked_ = false;
  uint32_t askedMs_ = 0;
  uint8_t answer_ = 0;
};
