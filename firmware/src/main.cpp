// Pipnik, a small display for your desk that shows how much is left of your Claude and OpenAI
// plans, and what your agents are up to.
//
// It holds no credentials and has no network connection. A small program on the Mac sends one
// line of JSON over USB every few seconds; Feeder.message in host/feeder.py describes it.
// This file is only the hardware: app.cpp decides what happens, ui.cpp draws it.

#include <Arduino.h>
#include <Preferences.h>
#include <esp_system.h>
#include <esp_timer.h>

#include "app.h"
#include "board.h"

// This board's WS2812 is wired for RGB byte order, while rgbLedWrite() sends GRB, so red
// and green are swapped here. Set to 0 if amber and red warnings show up green.
#ifndef LED_SWAP_RED_GREEN
#define LED_SWAP_RED_GREEN 1
#endif

static Preferences prefs;
static uint32_t frameMs = 0;  // how long the last frame took to draw and send

class MeterBoard : public Board {
 public:
  void setLed(Led led) override {
#if LED_SWAP_RED_GREEN && !defined(PIPNIK_S3)
    rgbLedWrite(pins::RGB_LED, led.g, led.r, led.b);
#else
    rgbLedWrite(pins::RGB_LED, led.r, led.g, led.b);
#endif
  }
  void save(const char* key, uint8_t value) override { prefs.putUChar(key, value); }
  Stream& mac() override { return Serial; }
  void addStatus(JsonObject hello) override {
#ifdef PIPNIK_S3
    hello["touch"] = touchReady();
    hello["contacts"] = touchCount();
    hello["board"] = "s3-lcd-320x480";
#else
    hello["board"] = "c6-lcd-147";
#endif
    hello["frame"] = frameMs;
    hello["heap"] = ESP.getFreeHeap();
    hello["up"] = (uint32_t)(esp_timer_get_time() / 1000000);
    hello["reset"] = (int)esp_reset_reason();  // why it last started, see device.py
  }
};

static MeterBoard board;
static App app(board);

// A quick press can come and go while a frame is being drawn, so an interrupt notes it. The
// contacts chatter for a few milliseconds both ways; only a change after some quiet counts,
// or letting go would look like pressing again.
static volatile bool pressed = false;
static volatile uint32_t pressedMs = 0;
static volatile uint32_t edgeMs = 0;
static void IRAM_ATTR onEdge() {
  const uint32_t now = millis();
  if (now - edgeMs > 20 && digitalRead(pins::BOOT_BTN) == LOW) {
    pressed = true;
    pressedMs = now;
  }
  edgeMs = now;
}

static bool buttonDown() {
  const bool down = digitalRead(pins::BOOT_BTN) == LOW || pressed;
  pressed = false;
#ifdef PIPNIK_S3
  static bool touching = false;
  const bool now = touchDown();
  if (now && !touching) pressedMs = millis();
  touching = now;
  return down || touching;
#else
  return down;
#endif
}

static void readSerial() {
  static char buf[2048];
  static size_t len = 0;
  static bool overflow = false;
  while (Serial.available()) {
    const int c = Serial.read();
    if (c < 0) break;
    if (c == '\n' || c == '\r') {
      if (len > 0 && !overflow) {
        buf[len] = '\0';
        app.handleLine(buf);
      }
      len = 0;
      overflow = false;
    } else if (len < sizeof(buf) - 1) {
      buf[len++] = (char)c;
    } else {
      overflow = true;  // discard the rest of an oversized line
    }
  }
}

void setup() {
#ifdef PIPNIK_S3
  pinMode(1, OUTPUT);
  digitalWrite(1, HIGH);  // speaker amplifier off
#else
  pinMode(pins::SD_CS, OUTPUT);
  digitalWrite(pins::SD_CS, HIGH);  // keep any inserted SD card off the shared bus
#endif
  pinMode(pins::BOOT_BTN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(pins::BOOT_BTN), onEdge, CHANGE);
  // The default 256-byte buffer silently drops the end of any longer update that arrives
  // while a frame is being drawn. Updates can pass 1000 bytes. Must precede begin().
  Serial.setRxBufferSize(4096);
  Serial.begin(115200);

  // A new one stands upright, with everybody on board.
  prefs.begin("meter", false);
  app.begin({prefs.getUChar("rot", 0), prefs.getUChar("bl", 0), prefs.getUChar("pal", 1),
             prefs.getUChar("best", 0), prefs.getUChar("look", 1)},
            millis());
  app.sayHello(0);
}

void loop() {
  const bool down = buttonDown();
  app.tick(millis(), (uint32_t)(esp_timer_get_time() / 1000000), down, pressedMs);
  readSerial();
  if (app.drawDue()) {
    const uint32_t start = millis();
    app.draw();
    frameMs = millis() - start;
  }
  delay(2);
}
