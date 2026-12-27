#if defined(PIPNIK_S3) && !defined(PIPNIK_SIM)
// LCDWiki ES3C35P. Adapted from AndyGJorgensen's Hosyond starter (MIT, docs/licences.txt).
#include <Arduino.h>
#include <Wire.h>
#include <atomic>
#include <driver/spi_master.h>
#include "board.h"

namespace {
constexpr int LCD_PIN_D0 = 11, LCD_PIN_D1 = 13, LCD_PIN_D2 = 14, LCD_PIN_D3 = 9;
constexpr int LCD_PIN_SCK = 12, LCD_PIN_CS = 10, LCD_SPI_HZ = 40000000;
constexpr int ROWS = 16, LCD_CHUNK_BYTES = PANEL_SHORT * ROWS * 2;
#define OP_WRITE_CMD   0x02
#define OP_WRITE_COLOR 0x32

typedef struct {
  uint8_t cmd;
  const uint8_t *data;
  uint8_t len;
  uint16_t delay_ms;
} init_cmd_t;

#define D(...) (const uint8_t[]){__VA_ARGS__}

// Vendor init sequence for the ES3C35P panel (LCDwiki Example_01_Simple_test).
// The panel stays black without it.
static const init_cmd_t k_init[] = {
  {0xF1, D(0x00), 1, 0},
  {0x60, D(0x00, 0x00, 0x00), 3, 0},
  {0x65, D(0x80), 1, 0},
  {0x79, D(0x06), 1, 0},
  {0x7B, D(0x00, 0x08, 0x08), 3, 0},
  {0x80, D(0x55, 0x62, 0x2F, 0x17, 0xF0, 0x52, 0x70, 0xD2, 0x52, 0x62, 0xEA), 11, 0},
  {0x81, D(0x26, 0x52, 0x72, 0x27), 4, 0},
  {0x84, D(0x92, 0x25), 2, 0},
  {0x87, D(0x10, 0x10, 0x58, 0x00, 0x02, 0x3A), 6, 0},
  {0x88, D(0x00, 0x00, 0x2C, 0x10, 0x04, 0x00, 0x00, 0x00, 0x01, 0x01, 0x01, 0x01, 0x01, 0x00, 0x06), 15, 0},
  {0x89, D(0x00, 0x00, 0x00), 3, 0},
  {0x8A, D(0x13, 0x00, 0x2C, 0x00, 0x00, 0x2C, 0x10, 0x10, 0x00, 0x3E, 0x19), 11, 0},
  {0x8B, D(0x15, 0xB1, 0xB1, 0x44, 0x96, 0x2C, 0x10, 0x97, 0x8E), 9, 0},
  {0x8C, D(0x1D, 0xB1, 0xB1, 0x44, 0x96, 0x2C, 0x10, 0x50, 0x0F, 0x01, 0xC5, 0x12, 0x09), 13, 0},
  {0x8D, D(0x0C), 1, 0},
  {0x8E, D(0x33, 0x01, 0x0C, 0x13, 0x01, 0x01), 6, 0},
  {0xB3, D(0x00, 0x30), 2, 0},
  {0xF1, D(0x00), 1, 0},
  {0x71, D(0xD0), 1, 0},
  {0x66, D(0x02, 0x3F), 2, 0},
  {0xBE, D(0x26, 0x00, 0x9D), 3, 0},
  {0x70, D(0x01, 0xA0, 0x11, 0x40, 0xE0, 0x00, 0x11, 0x69, 0x11, 0x00, 0x00, 0x1A), 12, 0},
  {0x90, D(0x04, 0x04, 0x55, 0x74, 0x00, 0x40, 0x43, 0x27, 0x27), 9, 0},
  {0x91, D(0x04, 0x04, 0x55, 0x75, 0x00, 0x40, 0x42, 0x27, 0x27), 9, 0},
  {0x92, D(0x04, 0x44, 0x55, 0xC0, 0x06, 0x00, 0x07, 0x05, 0x90, 0x27), 10, 0},
  {0x93, D(0x04, 0x43, 0x11, 0x00, 0x00, 0x00, 0x00, 0x05, 0x90, 0x27), 10, 0},
  {0x94, D(0x00, 0x00, 0x00, 0x00, 0x00, 0x00), 6, 0},
  {0x95, D(0x96, 0x16, 0x00, 0x00, 0xFF), 5, 0},
  {0x96, D(0x44, 0x53, 0x03, 0x12, 0x23, 0x24, 0x06, 0x05, 0x94, 0x27, 0x00, 0x44), 12, 0},
  {0x97, D(0x44, 0x53, 0x47, 0x56, 0x20, 0x20, 0x02, 0x01, 0x94, 0x27, 0x00, 0x44), 12, 0},
  {0xBA, D(0x55, 0x94, 0x2D, 0x94, 0x27), 5, 0},
  {0x9A, D(0x40, 0x00, 0x06, 0x00, 0x00, 0x00, 0x00), 7, 0},
  {0x9B, D(0x00, 0x00, 0x06, 0x00, 0x00, 0x00, 0x00), 7, 0},
  {0x9C, D(0x5C, 0x12, 0x00, 0x00, 0x10, 0x12, 0x00, 0x00, 0x10, 0x02, 0x00, 0x00, 0x00), 13, 0},
  {0x9D, D(0x8A, 0x51, 0x00, 0x00, 0x00, 0x80, 0x1E, 0x01), 8, 0},
  {0x9E, D(0x51, 0x00, 0x00, 0x00, 0x80, 0x1E, 0x01), 7, 0},
  {0xB4, D(0x1D, 0x1C, 0x1E, 0x0B, 0x14, 0x02, 0x13, 0x09, 0x1E, 0x00, 0x1E, 0x10), 12, 0},
  {0xB5, D(0x1D, 0x1C, 0x1E, 0x0A, 0x15, 0x03, 0x11, 0x08, 0x1E, 0x01, 0x1E, 0x12), 12, 0},
  {0xB6, D(0x77, 0x77, 0x00, 0x0A, 0xFF, 0x0A, 0xFF), 7, 0},
  {0x86, D(0xCD, 0x04, 0xB1, 0x02, 0x58, 0x12, 0x58, 0x0C, 0x13, 0x01, 0xA5, 0x00, 0xA5, 0xA5), 14, 0},
  {0xB7, D(0x07, 0x0A, 0x0E, 0x06, 0x05, 0x03, 0x2B, 0x03, 0x03, 0x42, 0x07, 0x10, 0x10, 0x2E, 0x3F, 0x0D), 16, 0},
  {0xB8, D(0x07, 0x0A, 0x0D, 0x05, 0x05, 0x02, 0x2B, 0x02, 0x03, 0x42, 0x06, 0x10, 0x0F, 0x2E, 0x3F, 0x0D), 16, 0},
  {0xB9, D(0x23, 0x23), 2, 0},
  {0xBF, D(0x10, 0x14, 0x14, 0x0B, 0x0B, 0x0B), 6, 0},
  {0xF2, D(0x00), 1, 0},
  {0x73, D(0x04, 0xDA, 0x12, 0x54, 0x47), 5, 0},
  {0x77, D(0x6B, 0x5B, 0xFD, 0xC3, 0xC5), 5, 0},
  {0x7A, D(0x15, 0x27), 2, 0},
  {0x7B, D(0x04, 0x57), 2, 0},
  {0x7E, D(0x01, 0x0E), 2, 0},
  {0xBF, D(0x36), 1, 0},
  {0xE3, D(0x40, 0x40), 2, 0},
  {0xF0, D(0x00), 1, 0},
  {0xD0, D(0x00), 1, 0},
  {0x2A, D(0x00, 0x00, 0x01, 0x3F), 4, 0},
  {0x2B, D(0x00, 0x00, 0x01, 0xDF), 4, 0},
  {0x21, nullptr, 0, 0},     // INVON (panel needs inverted data)
  {0x11, nullptr, 0, 120},   // SLPOUT
  {0x29, nullptr, 0, 0},     // DISPON
  {0x2C, nullptr, 0, 0},
  {0x3A, D(0x01), 1, 0},     // COLMOD as the vendor sets it (renders RGB565)
  {0x36, D(0x00), 1, 0},
  {0x35, D(0x01), 1, 20},    // TEON
};

static spi_device_handle_t s_dev;
static uint16_t *s_bounce;  // internal DMA buffer, LCD_CHUNK_BYTES
alignas(4) static uint8_t s_param[32];  // RAM copy of command params (longest init entry is 16 bytes)

// Must match the vendor framing exactly: per-transaction cmd/addr widths and params sent from a
// RAM buffer. Device-level widths + SPI_TRANS_USE_TXDATA leave the panel black after a hard reset.
static void write_cmd(uint8_t cmd, const uint8_t *data, size_t len) {
  if (len > sizeof(s_param)) return;  // longest vendor init entry is 16 bytes
  spi_transaction_ext_t e;
  memset(&e, 0, sizeof(e));
  e.base.flags = SPI_TRANS_VARIABLE_CMD | SPI_TRANS_VARIABLE_ADDR;
  e.command_bits = 8;
  e.address_bits = 24;
  e.base.cmd = OP_WRITE_CMD;
  e.base.addr = (uint32_t)cmd << 8;
  e.base.length = len * 8;
  if (len) { memcpy(s_param, data, len); e.base.tx_buffer = s_param; }
  ESP_ERROR_CHECK(spi_device_polling_transmit(s_dev, (spi_transaction_t *)&e));
}

static void set_window(int x1, int y1, int x2, int y2) {
  const uint8_t ca[4] = {(uint8_t)(x1 >> 8), (uint8_t)x1, (uint8_t)(x2 >> 8), (uint8_t)x2};
  const uint8_t ra[4] = {(uint8_t)(y1 >> 8), (uint8_t)y1, (uint8_t)(y2 >> 8), (uint8_t)y2};
  write_cmd(0x2A, ca, 4);
  write_cmd(0x2B, ra, 4);
}

static void write_pixels(const uint16_t *px, size_t bytes) {
  spi_transaction_ext_t e;
  memset(&e, 0, sizeof(e));
  e.base.flags = SPI_TRANS_MODE_QIO | SPI_TRANS_VARIABLE_CMD | SPI_TRANS_VARIABLE_ADDR;  // data on 4 lines
  e.command_bits = 8;
  e.address_bits = 24;
  e.base.cmd = OP_WRITE_COLOR;
  e.base.addr = 0x3C << 8;  // RAMWRC, as the vendor driver does (RAMWR 0x2C leaves the panel black)
  e.base.length = bytes * 8;
  e.base.tx_buffer = px;
  ESP_ERROR_CHECK(spi_device_polling_transmit(s_dev, (spi_transaction_t *)&e));
}

bool lcd_init() {
  s_bounce = (uint16_t *)heap_caps_malloc(LCD_CHUNK_BYTES, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
  if (!s_bounce) return false;

  spi_bus_config_t bus = {};
  bus.data0_io_num = LCD_PIN_D0;
  bus.data1_io_num = LCD_PIN_D1;
  bus.data2_io_num = LCD_PIN_D2;
  bus.data3_io_num = LCD_PIN_D3;
  bus.sclk_io_num = LCD_PIN_SCK;
  bus.max_transfer_sz = LCD_CHUNK_BYTES;
  bus.flags = SPICOMMON_BUSFLAG_MASTER | SPICOMMON_BUSFLAG_IOMUX_PINS | SPICOMMON_BUSFLAG_QUAD;
  if (spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO) != ESP_OK) return false;

  // Command/address widths are set per transaction (see write_cmd)
  spi_device_interface_config_t dev = {};
  dev.mode = 0;
  dev.clock_speed_hz = LCD_SPI_HZ;
  dev.spics_io_num = LCD_PIN_CS;
  dev.queue_size = 1;
  dev.flags = SPI_DEVICE_HALFDUPLEX;
  if (spi_bus_add_device(SPI2_HOST, &dev, &s_dev) != ESP_OK) return false;

  for (const init_cmd_t &c : k_init) {
    write_cmd(c.cmd, c.data, c.len);
    if (c.delay_ms) delay(c.delay_ms);
  }
  return true;
}

bool connected = false;
bool readTouch(uint8_t reg, uint8_t* data, size_t count) {
  Wire.beginTransmission(0x55);
  Wire.write(0);
  Wire.write(reg);
  if (Wire.endTransmission(false) || Wire.requestFrom(uint8_t(0x55), count) != count) return false;
  return Wire.readBytes(data, count) == count;
}

// A short contact may begin and end during a single frame. Poll independently,
// latch its leading edge, and bridge the short gaps between controller reports.
std::atomic<uint32_t> contacts{0};
std::atomic<bool> held{false};
void sampleTouch(void*) {
  uint32_t last = 0;
  for (;;) {
    uint8_t status, count, reports[7 * 10];
    bool active = false;
    if (readTouch(0x10, &status, 1) && (status & 8) &&
        readTouch(9, &count, 1) && count && count <= 10 &&
        readTouch(0x14, reports, 7 * count)) {
      for (int i = 0; i < count; ++i) active |= (reports[7 * i] & 0x80) != 0;
    }
    if (active) {
      last = millis();
      if (!held.exchange(true)) ++contacts;
    } else if (millis() - last > 35) {
      held = false;
    }
    vTaskDelay(pdMS_TO_TICKS(8));
  }
}
}  // namespace

void initHosyond() {
  ledcAttach(pins::LCD_BL, 12000, 8);
  ledcWrite(pins::LCD_BL, 0);
  if (!lcd_init()) abort();
  Wire.begin(38, 39, 400000);
  pinMode(48, OUTPUT);
  digitalWrite(48, LOW);
  delay(100);
  digitalWrite(48, HIGH);
  delay(100);
  uint8_t version;
  connected = readTouch(0, &version, 1) &&
              xTaskCreatePinnedToCore(sampleTouch, "touch", 4096, nullptr, 2, nullptr, 0) == pdPASS;
}

bool touchReady() { return connected; }

uint32_t touchCount() { return contacts.load(); }

bool touchDown() {
  static uint32_t seen = 0;
  const uint32_t count = contacts.load();
  const bool down = count != seen || held.load();
  seen = count;
  return down;
}

// ST77922 cannot swap axes. Gather strips in native panel order for QSPI DMA.
void sendHosyond(const uint16_t* pixels, uint8_t rotation) {
  static_assert(PANEL_LONG % ROWS == 0);
  for (int top = 0; top < PANEL_LONG; top += ROWS) {
    if (rotation == 0) {
      memcpy(s_bounce, pixels + top * PANEL_SHORT, LCD_CHUNK_BYTES);
    } else {
      uint16_t* dst = s_bounce;
      for (int y = top; y < top + ROWS; ++y) {
        for (int x = 0; x < PANEL_SHORT; ++x) {
          int i = y * PANEL_SHORT + x;
          if (rotation & 1) i = (PANEL_SHORT - 1 - x) * PANEL_LONG + y;
          if (rotation & 2) i = PIXELS - 1 - i;
          *dst++ = pixels[i];
        }
      }
    }
    set_window(0, top, PANEL_SHORT - 1, top + ROWS - 1);
    write_pixels(s_bounce, LCD_CHUNK_BYTES);
  }
}
#endif
