// Sharp LS032B7DD02 memory LCD (336 px x 536 lines), used landscape (536 x 336).
//
// On the wire every line is [6 mode/dummy bits | 10-bit address, LSB first]
// [336 data bits, MSB = first pixel, 1 = white], so with the header packed
// into two bytes each line is LINE_BYTES = 44 bytes and a run of consecutive
// lines is one contiguous buffer (+2 trailing dummy bytes).
//
// Landscape (x, y) -> panel line x, pixel 335 - y.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define LCD_W       536     // landscape width  = panel lines
#define LCD_H       336     // landscape height = pixels per panel line
#define LINE_BYTES  44
#define LCD_REGION_BYTES(n) ((n) * LINE_BYTES + 2)   // even: sent as 16-bit words
// SCLK to ask for (lcd_init gets the closest rate at or below it): 8.33 MHz
// (clk_peri 200 or 150 MHz / 24 or 18).  Sharp rates the panel at 2 MHz; one
// panel was clean at 12.5 MHz, later ones only up to ~9.4, so a margin below
// that (src/lcdspeed.c sweeps the speeds to check a panel)
#define LCD_BAUD_SAFE 8340000
// region buffers must be 2-byte aligned (DMA in halfwords)

void lcd_init(uint32_t baud);   // returns with the panel cleared (white) and on
uint32_t lcd_baud(void);
void lcd_clear(void);           // all clear (white), blocking

// prepare a buffer for panel lines first..first+n-1 (headers, white data)
void lcd_region_init(uint8_t *buf, int first, int n);
// pixel (x, y) inside a region buffer that starts at panel line `first`
static inline void lcd_region_px(uint8_t *buf, int first, int x, int y, bool white) {
    int col = LCD_H - 1 - y;
    uint8_t *p = buf + (x - first) * LINE_BYTES + 2 + (col >> 3);
    uint8_t m = 0x80 >> (col & 7);
    *p = white ? (*p | m) : (*p & ~m);
}
static inline bool lcd_region_px_get(const uint8_t *buf, int first, int x, int y) {   // true = white
    int col = LCD_H - 1 - y;
    return buf[(x - first) * LINE_BYTES + 2 + (col >> 3)] & (0x80 >> (col & 7));
}

// send a region buffer by DMA; returns at once (lcd_wait() before touching it)
void lcd_send_async(const uint8_t *buf, int n);
bool lcd_busy(void);
void lcd_wait(void);
