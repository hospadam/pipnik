# What others made

The firmware on your board has the work of others in it:

| | Licence |
|---|---|
| [LovyanGFX](https://github.com/lovyan03/LovyanGFX) by lovyan03, with parts of Adafruit_GFX, Adafruit_ILI9341 and Bodmer's TFT_eSPI | [MIT and BSD](https://github.com/lovyan03/LovyanGFX/blob/master/license.txt) |
| The letters, which come with it: FreeSans of [GNU FreeFont](https://www.gnu.org/software/freefont/), made into bitmaps by Adafruit, and a small one from TFT_eSPI | BSD, for the bitmaps |
| [ArduinoJson](https://github.com/bblanchon/ArduinoJson) by Benoît Blanchon | [MIT](https://github.com/bblanchon/ArduinoJson/blob/7.x/LICENSE.txt) |
| [Hosyond display and touch drivers](https://github.com/AndyGJorgensen/hosyond-esp32-s3-3.5-touchscreen-starter) by AndyGJorgensen, on the S3 only | MIT |
| [Arduino core for the ESP32](https://github.com/espressif/arduino-esp32) by Espressif and many others | [LGPL 2.1 or later](https://github.com/espressif/arduino-esp32/blob/master/LICENSE.md) |
| [ESP-IDF](https://github.com/espressif/esp-idf) by Espressif, on which that is built, with FreeRTOS, TLSF, Newlib and more inside | [Apache 2.0](https://github.com/espressif/esp-idf/blob/master/LICENSE) and [others](https://docs.espressif.com/projects/esp-idf/en/stable/esp32c6/COPYRIGHT.html) |

The LGPL is there so that you can put a changed version of the Arduino core into your firmware; all it takes to
build it is in this repository.

The [web page](https://hospadam.github.io/pipnik/) runs the same firmware, so the first three are in it as well.
In place of the last two, it has these:

| | Licence |
|---|---|
| [wasi-libc](https://github.com/WebAssembly/wasi-libc) with [musl](https://musl.libc.org) in it, the C library | MIT and BSD |
| [libc++](https://libcxx.llvm.org) of the LLVM project, the C++ library | Apache 2.0 with LLVM exceptions |
| The runtime library of [Zig](https://ziglang.org), whose compiler builds it | MIT |
| [B612](https://github.com/polarsys/b612), the typeface that Airbus had made for its cockpits | [SIL Open Font License](https://openfontlicense.org) |

All these licences are in [licences.txt](licences.txt), which is also attached to every release.

[esptool](https://github.com/espressif/esptool) (GPL 2 or later) writes the firmware to the board. It is not
part of Pipnik, which only fetches and runs it.
