// The meter's behaviour, apart from the hardware it runs on: main.cpp runs it on the
// board, and sim/emulator.cpp on the Mac, for previews and tests.
#pragma once

#include <ArduinoJson.h>

#include "model.h"

class Stream;

// What the app needs from whatever it runs on.
class Board {
 public:
  virtual ~Board() {}
  virtual void setLed(Led led) = 0;
  virtual void save(const char* key, uint8_t value) = 0;  // survives a restart
  virtual Stream& mac() = 0;                              // where replies to the Mac go
  virtual void addStatus(JsonObject hello) = 0;           // more to say in a "hello"
};

class App {
 public:
  explicit App(Board& board) : board_(board) {}

  // What Board::save has kept since last time.
  struct Saved {
    uint8_t rotation;
    uint8_t brightness;
    uint8_t companion;  // whether to show it before the Mac has had a say
    uint8_t best;       // at the game
    uint8_t look;       // see App::setLook
  };
  void begin(const Saved& saved, uint32_t ms);

  // One line of JSON from the Mac: an update (see Feeder.message in host/feeder.py), or a
  // command with a "cmd" field.
  void handleLine(const char* line);

  // Call often. `uptime` is in seconds and, unlike `ms`, must not wrap around. `downMs` is
  // when the button last went down, which can be a little before anyone looked.
  void tick(uint32_t ms, uint32_t uptime, bool buttonDown, uint32_t downMs);

  bool drawDue() const;
  void draw();
  void sayHello(uint32_t id);
  const Model& model() const { return m_; }

 private:
  void applyUpdate(const JsonDocument& doc);
  void press(Press p);
  void tap();
  void gameEnded();
  void pressInGame(Press p, bool down, uint32_t late);
  void openPage(Page page);
  void showNews();
  void badgeSeen();
  void setRotation(uint8_t r);
  void setBrightness(uint8_t step);
  void setLook(uint8_t look);
  void boardShip();
  void steer();
  void toast(const char* text, uint32_t duration = TOAST_MS);
  void noticeResets(uint32_t now);
  void updateLight();
  void updateLed();
  uint32_t until(uint32_t duration) const;

  Board& board_;
  Model m_{};
  Button button_;
  uint32_t tickMs_ = 0;
  uint32_t uptime_ = 0;
  int64_t epochOffset_ = 0;  // Unix seconds minus uptime
  uint32_t lastHostMs_ = 0;
  uint32_t resetsNoticed_ = 0;  // Unix seconds up to which that has been done

  // The Mac's running totals as last seen; going up is what sets off a celebration.
  bool totalsKnown_ = false;
  uint8_t level_ = 0;
  bool levelUpDue_ = false;  // held back while an agent needs input

  bool gameWasOn_ = false;
  int announced_ = -1;  // the badge that was shown last

  uint8_t rotation_ = 0;
  uint8_t brightness_ = 0;  // index into the brightness steps
  uint8_t look_ = 0;
  float light_ = 0;         // backlight level right now, on its way to where it should be
  uint32_t lightMs_ = 0;
  int shownLight_ = -1;
  Led shownLed_{1, 1, 1};

  bool dirty_ = true;
  uint32_t drawnMs_ = 0;
};
