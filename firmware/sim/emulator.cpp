// The meter on the Mac: the board's own code with the hardware replaced by stand-ins and
// the clock under control. scripts/preview.py uses it to draw every screen, and
// tests/test_meter.py to check how the meter behaves.
//
//   emulator <rotation 0-3>
//
// Reads from stdin the same lines the board gets over USB and answers on stdout as it
// does. Some extra commands stand in for the outside world:
//
//   {"sim":"wait","ms":5000}     time passes
//   {"sim":"button","v":true}    the button goes down, or up with false
//   {"sim":"build","n":5,"off":3}  plays the game on for that many floors, putting each this
//                                many pixels to the left or right of the one below, in turn

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <string>

#include "../src/app.h"
#include "../src/ui.h"

class Stdout : public Stream {
 public:
  size_t write(const uint8_t* data, size_t len) override { return fwrite(data, 1, len, stdout); }
  void flush() override { fflush(stdout); }
};

class SimBoard : public Board {
 public:
  void setLed(Led) override {}
  void save(const char* key, uint8_t value) override {
    if (!strcmp(key, "rot")) savedRotation = value;
    if (!strcmp(key, "bl")) savedBrightness = value;
    if (!strcmp(key, "best")) savedBest = value;
    if (!strcmp(key, "look")) savedLook = value;
  }
  Stream& mac() override { return out_; }
  void addStatus(JsonObject hello) override {
    hello["saved"][0] = savedRotation;
    hello["saved"][1] = savedBrightness;
    hello["saved"][2] = savedBest;
    hello["saved"][3] = savedLook;
  }
  int savedRotation = -1;
  int savedBrightness = -1;
  int savedBest = -1;
  int savedLook = -1;

 private:
  Stdout out_;
};

int main(int argc, char** argv) {
  static const uint32_t STEP = 10;  // milliseconds per turn of the board's loop
  SimBoard board;
  App app(board);
  uint32_t ms = 1000;
  bool down = false;
  uint32_t downMs = 0;
  app.begin({(uint8_t)(argc > 1 ? atoi(argv[1]) : 0), 0, 1, 0, 0}, ms);
  app.tick(ms, ms / 1000, down, downMs);

  std::string line;
  while (std::getline(std::cin, line)) {
    JsonDocument doc;
    const bool ok = !deserializeJson(doc, line);
    const char* sim = ok ? (doc["sim"] | "") : "";
    if (!strcmp(sim, "wait")) {
      for (uint32_t end = ms + (doc["ms"] | 0u); ms < end;) {
        ms += STEP;
        app.tick(ms, ms / 1000, down, downMs);
      }
    } else if (!strcmp(sim, "build")) {
      const Tower& game = app.model().tower;
      const int want = game.floors() + (doc["n"] | 1);
      const float off = doc["off"] | 0.0f;
      for (uint32_t end = ms + 600000; ms < end && game.playing() && game.floors() < want;) {
        ms += 2;
        app.tick(ms, ms / 1000, down, downMs);
        const float at = game.carried().x - game.floor(game.floors()).x;
        if (game.phase() == Tower::Phase::Carry && fabsf(at - (game.floors() % 2 ? off : -off)) < 0.4f) {
          app.handleLine("{\"cmd\":\"press\"}");
        }
      }
    } else if (!strcmp(sim, "button")) {
      down = doc["v"] | false;
      if (down) downMs = ms;
    } else {
      app.handleLine(line.c_str());
      app.tick(ms, ms / 1000, down, downMs);
    }
    fflush(stdout);
  }
  return 0;
}
