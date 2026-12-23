// The few Arduino names the meter uses, for building it on the Mac.
#pragma once

#include <cmath>
#include <cstdarg>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>

class Stream {
 public:
  virtual ~Stream() {}
  virtual size_t write(const uint8_t* data, size_t len) = 0;
  virtual void flush() {}

  void println(const char* s) {
    write((const uint8_t*)s, strlen(s));
    write((const uint8_t*)"\n", 1);
  }

  void printf(const char* fmt, ...) {
    char buf[256];
    va_list args;
    va_start(args, fmt);
    const int n = vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);
    if (n > 0) write((const uint8_t*)buf, (size_t)n < sizeof(buf) ? (size_t)n : sizeof(buf) - 1);
  }
};
