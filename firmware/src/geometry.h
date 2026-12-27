#pragma once

// Both panels draw at their native resolution.
// The sprite stride must be a multiple of four pixels.
#ifdef PIPNIK_S3
constexpr bool LARGE_PANEL = true;
constexpr int PANEL_SHORT = 320, PANEL_LONG = 480;
#else
constexpr bool LARGE_PANEL = false;
constexpr int PANEL_SHORT = 172, PANEL_LONG = 320;
#endif

constexpr int PIXELS = PANEL_SHORT * PANEL_LONG;
