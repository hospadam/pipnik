// LovyanGFX has to run on something it knows. In the emulator and in the web page this is there before
// everything else and makes it think of a desktop with SDL, which nobody has to install: the meter only
// draws into memory, so nothing ever calls it. What LovyanGFX does ask for is in no_sdl.cpp.
#pragma once
#define LGFX_SDL
#define SDL_h_
struct SDL_Window;
struct SDL_Renderer;
struct SDL_Texture;
struct SDL_mutex;
enum SDL_Keymod {};
enum SDL_KeyCode { SDLK_UNKNOWN };
