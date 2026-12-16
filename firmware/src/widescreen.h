// Widescreen for Pokemon Red / Blue: draws WS_EXT extra Game Boy pixels left
// and right of the 160-pixel screen from the game's own map data, so more of
// the overworld is visible without stretching.  The extra columns are white
// wherever the game isn't showing the map (battles, full-screen menus).
//
// Plain C over Peanut-GB's state, so tools/host/harness.c can run it on a PC.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct gb_s;

#define WS_EXT  35                       // extra GB pixels each side
#define WS_W    (160 + 2 * WS_EXT)      // 230: width of a widened frame

// is this ROM one we know the memory layout of?
bool ws_supported(const uint8_t *rom, size_t rom_size);
// call from the line callback for every line, with that line's pixels
// (shade 0..3; line 0 may be redrawn): records the line's palettes, and at
// line 0 latches scroll and map state for the frame being drawn and, on the
// overworld, holds the scroll back a frame so it matches the sprites (see
// widescreen.c)
void ws_line(struct gb_s *gb, int ly, uint8_t *px);
// call after every emulated frame (drawn or not): records map object state
// and the frame's scroll
void ws_tick(struct gb_s *gb);
// fill columns 0..WS_EXT-1 and WS_EXT+160.. of each row of a finished frame
// (rows of WS_W bytes, shade 0..3, centre already drawn); enable = setting.
// Returns true if map was drawn, false if the sides were left white.  A
// frame with no lines drawn (LCD off) is left untouched.
bool ws_fill(struct gb_s *gb, const uint8_t *rom, size_t rom_size, uint8_t frame[][WS_W], bool enable);

// letterboxed scenes (the intro): true while the panel should show rows
// WS_LB_ROW0.. of the frame's centre scaled to the full width (see
// widescreen.c); call once per shown frame, after ws_fill
#define WS_LB_ROW0 22
bool ws_letterbox(const uint8_t frame[][WS_W], bool enable);
