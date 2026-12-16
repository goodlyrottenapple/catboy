// Display SPI speed sweep: steps the LS032's SCLK up from 2 MHz to 12.5, ~4 s
// each, redrawing a checkerboard + grey ramp continuously with the speed in
// big digits, so the fastest clean speed for a panel can be read off.
// (Sharp rates the panel at 2 MHz; the emulator runs it much faster.)
#include <stdio.h>
#include <string.h>

#include "board.h"
#include "font5x8.h"
#include "hardware/clocks.h"
#include "hardware/spi.h"
#include "lcd.h"
#include "pico/stdlib.h"

static uint8_t fb[LCD_REGION_BYTES(LCD_W)] __attribute__((aligned(4)));

static void px(int x, int y, bool white) {
    if (x >= 0 && x < LCD_W && y >= 0 && y < LCD_H)
        lcd_region_px(fb, 0, x, y, white);
}

static void rect(int x, int y, int w, int h, bool white) {
    for (int i = x; i < x + w; i++)
        for (int j = y; j < y + h; j++)
            px(i, j, white);
}

static void text(int x, int y, const char *s, int sc) {
    for (; *s; s++, x += (FONT_W + 1) * sc)
        for (int r = 0; r < FONT_H; r++)
            for (int i = 0; i < FONT_W; i++)
                if (FONT[*s - 32][r] >> (7 - i) & 1)
                    rect(x + i * sc, y + r * sc, sc, sc, false);
}

static void draw(uint32_t hz, int frame) {
    static const uint8_t BAYER[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
    lcd_region_init(fb, 0, LCD_W);
    for (int x = 0; x < LCD_W; x++)
        for (int y = 0; y < LCD_H; y++) {
            bool black = x < LCD_W / 2 ? ((x + y + frame) & 1)                  // checker, flips each frame
                                       : BAYER[x & 3][y & 3] < (y * 17 / LCD_H);   // grey ramp, top to bottom
            if (black)
                px(x, y, false);
        }
    char s[24];
    snprintf(s, sizeof s, "%.2f MHz", hz / 1e6);
    int w = (int)strlen(s) * (FONT_W + 1) * 6;
    rect((LCD_W - w) / 2 - 12, LCD_H / 2 - 36, w + 24, 72, true);
    text((LCD_W - w) / 2, LCD_H / 2 - 24, s, 6);
}

int main(void) {
    stdio_init_all();
    // clk_peri from clk_sys, as the emulator does (the SDK leaves it on 48 MHz)
    clock_configure_undivided(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS, clock_get_hz(clk_sys));
    lcd_init(2000000);
    static const uint32_t WANT[] = {2000000, 3000000, 4000000, 5000000, 6250000, 6820000,
                                    7500000, 8400000, 9400000, 10720000, 12500000};
    for (;;)
        for (unsigned i = 0; i < sizeof WANT / sizeof WANT[0]; i++) {
            uint32_t hz = spi_set_baudrate(LCD_SPI, WANT[i]);
            printf("lcd %.2f MHz\n", hz / 1e6);
            absolute_time_t end = make_timeout_time_ms(4000);
            for (int f = 0; !time_reached(end); f++) {
                draw(hz, f);
                lcd_send_async(fb, LCD_W);
                lcd_wait();
            }
        }
}
