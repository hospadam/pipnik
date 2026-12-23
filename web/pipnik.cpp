// The meter in a web page: the board's own code, as WebAssembly, with the page for a panel, a light
// and a button. web/build.py compiles it, and web/page/meter.js is what calls it.

#include <vector>

#include "../firmware/src/app.h"
#include "../firmware/src/draw.h"
#include "../firmware/src/planets.h"
#include "../firmware/src/ui.h"

#define TO_PAGE(name) extern "C" __attribute__((import_module("page"), import_name(#name)))
#define FROM_PAGE(name) extern "C" __attribute__((export_name(#name)))

TO_PAGE(hear) void pageHear(const char* text, size_t length);  // what the meter says to the Mac
TO_PAGE(light) void pageLight(int r, int g, int b);

class ToPage : public Stream {
 public:
  size_t write(const uint8_t* data, size_t length) override {
    pageHear((const char*)data, length);
    return length;
  }
};

class PageBoard : public Board {
 public:
  void setLed(Led led) override { pageLight(led.r, led.g, led.b); }
  void save(const char*, uint8_t) override {}  // every visit starts anew
  Stream& mac() override { return out_; }
  void addStatus(JsonObject) override {}

 private:
  ToPage out_;
};

static PageBoard board;
static App app(board);
static char line[2048];
static uint32_t pixels[320 * 172];

// Red, green, blue and alpha, as a canvas takes them, of a pixel with its high byte first.
static uint32_t rgba(uint16_t pixel, uint32_t alpha = 255) {
  const uint16_t c = (uint16_t)(pixel << 8 | pixel >> 8);
  const uint32_t r = c >> 11, g = c >> 5 & 63, b = c & 31;
  return alpha << 24 | (b * 255 / 31) << 16 | (g * 255 / 63) << 8 | (r * 255 / 31);
}

// Upright, bright, with the companion on board, and in the case.
FROM_PAGE(start) void start(uint32_t ms) { app.begin({0, 0, 1, 0, 3}, ms); }

// The page puts a line from the Mac here, with a zero at the end, and then calls handleLine.
FROM_PAGE(inbox) char* inbox() { return line; }
FROM_PAGE(handleLine) void handleLine() { app.handleLine(line); }

// Call often. Returns whether there is a new picture.
FROM_PAGE(tick) bool tick(uint32_t ms, bool buttonDown, uint32_t downMs) {
  app.tick(ms, ms / 1000, buttonDown, downMs);
  if (!app.drawDue()) return false;
  app.draw();
  const uint16_t* panel = uiPixels();
  for (int i = uiWidth() * uiHeight(); i-- > 0;) pixels[i] = rgba(panel[i]);
  return true;
}
FROM_PAGE(picture) const uint32_t* picture() { return pixels; }
FROM_PAGE(brightness) int brightness() { return uiBrightness(); }

// What it shows, and how far it has got, for the page to go along with.
FROM_PAGE(screen) const char* screen() { return screenName(screenFor(app.model())); }
FROM_PAGE(height) float height() { return altitude(app.model()); }
FROM_PAGE(stop) int stop() { return app.model().stop; }

// A planet for the sky of the page, in the middle of a picture of `width` by `height` with nothing
// around it. What is behind an edge that is not all there shows when it is drawn on black and on white.
FROM_PAGE(planet) const uint32_t* planet(int kind, int r, int width, int height) {
  static std::vector<uint32_t> out;
  Gfx on[2];
  for (Gfx& g : on) {
    g.setColorDepth(16);
    if (!g.createSprite(width, height)) return nullptr;
    g.fillScreen(&g == on ? 0x0000 : 0xFFFF);
    drawPlanet(g, width / 2, height / 2, r, (Planet)kind);
  }
  const uint16_t *black = (uint16_t*)on[0].getBuffer(), *white = (uint16_t*)on[1].getBuffer();
  out.resize(width * height);
  for (int i = 0; i < width * height; i++) {
    const uint32_t behind = (rgba(white[i]) >> 8 & 255) - (rgba(black[i]) >> 8 & 255);
    out[i] = rgba(black[i], 255 - (behind & 255));
  }
  return out.data();
}
