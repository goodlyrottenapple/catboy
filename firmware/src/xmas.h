#pragma once

#include "lcd.h"

// The caller owns the LCD, buttons and audio. The scene uses two DMA
// buffers and one static background until the next hardware reset.
_Noreturn void xmas_run(uint8_t fb[2][LCD_REGION_BYTES(LCD_W)], uint8_t *bg);
