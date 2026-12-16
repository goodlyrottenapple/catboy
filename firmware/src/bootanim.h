// The "CAT BOY" power-on animation and chime, for programs other than the
// emulator (which draws it through its own renderer on core 1).
#pragma once
#include <stdint.h>

// Plays it on core 0: draws into two full-panel region buffers
// (LCD_REGION_BYTES(LCD_W) each) by turns while the panel takes the other,
// and runs the chime through audio.c (calls audio_init(); audio_pause() at
// the end).  Any button skips it.  The panel must be initialised; settings
// loaded (volume, grey style).  Returns the number of panel frames shown.
int boot_anim_play(uint8_t *buf0, uint8_t *buf1);
