// Board-specific pins and display drivers.
#pragma once

#define LGFX_USE_V1
#include <LovyanGFX.hpp>

#include "geometry.h"

namespace pins {
#ifdef PIPNIK_S3
constexpr int BOOT_BTN = 0, RGB_LED = 40, LCD_BL = 41;
#else
constexpr int LCD_MOSI = 6;
constexpr int LCD_SCLK = 7;
constexpr int LCD_CS = 14;
constexpr int LCD_DC = 15;
constexpr int LCD_RST = 21;
constexpr int LCD_BL = 22;   // backlight, active high
constexpr int SD_CS = 4;     // microSD shares the LCD's SPI bus
constexpr int RGB_LED = 8;   // WS2812; strap pin, so never drive it before setup()
constexpr int BOOT_BTN = 9;  // the only user button, active low
#endif
}  // namespace pins

#ifdef PIPNIK_SIM

// Without the board: an off-screen stand-in with the panel's dimensions.
class MeterDisplay : public lgfx::LGFX_Sprite {
 public:
  void init() { resize(0); }
  void setRotation(uint8_t r) { resize(r); }
  void setBrightness(uint8_t level) { brightness = level; }
  uint8_t brightness = 0;

 private:
  void resize(uint8_t r) {
    deleteSprite();
    setColorDepth(16);
    createSprite((r & 1) ? PANEL_LONG : PANEL_SHORT, (r & 1) ? PANEL_SHORT : PANEL_LONG);
  }
};

#elif defined(PIPNIK_S3)

void initHosyond();
bool touchDown();
bool touchReady();
uint32_t touchCount();
void sendHosyond(const uint16_t* pixels, uint8_t rotation);

#else

class MeterDisplay : public lgfx::LGFX_Device {
  lgfx::Panel_ST7789 _panel;
  lgfx::Bus_SPI _bus;
  lgfx::Light_PWM _light;

 public:
  MeterDisplay() {
    {
      auto cfg = _bus.config();
      cfg.spi_host = SPI2_HOST;  // the C6's only general-purpose SPI host
      cfg.spi_mode = 0;
      cfg.freq_write = 40000000;
      cfg.freq_read = 4000000;  // at 8 MHz some pixels are misread
      cfg.pin_sclk = pins::LCD_SCLK;
      cfg.pin_mosi = pins::LCD_MOSI;
      cfg.pin_miso = -1;
      cfg.pin_dc = pins::LCD_DC;
      cfg.use_lock = true;
      _bus.config(cfg);
      _panel.setBus(&_bus);
    }
    {
      auto cfg = _panel.config();
      cfg.pin_cs = pins::LCD_CS;
      cfg.pin_rst = pins::LCD_RST;
      cfg.pin_busy = -1;
      cfg.panel_width = 172;
      cfg.panel_height = 320;
      // The 172-wide glass sits centred in the controller's 240-column memory.
      cfg.offset_x = 34;
      cfg.offset_y = 0;
      cfg.offset_rotation = 0;
      cfg.readable = true;       // over the same wire that it is written with...
      cfg.dummy_read_pixel = 8;  // ...after so many bits that mean nothing
      cfg.invert = true;      // IPS panel: without inversion colours come out negative
      cfg.rgb_order = false;
      cfg.bus_shared = true;  // microSD is on the same MOSI/SCLK
      _panel.config(cfg);
    }
    {
      auto cfg = _light.config();
      cfg.pin_bl = pins::LCD_BL;
      cfg.invert = false;
      cfg.freq = 12000;
      cfg.pwm_channel = 0;
      _light.config(cfg);
      _panel.setLight(&_light);
    }
    setPanel(&_panel);
  }
};

#endif  // PIPNIK_SIM
