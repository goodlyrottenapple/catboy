#include "ui.h"

#include <stdio.h>
#include <string.h>

#include "font5x8.h"
#include "lcd.h"
#include "audio.h"
#include "storage.h"

#define JOYPAD_A      0x01
#define JOYPAD_B      0x02
#define JOYPAD_START  0x08
#define JOYPAD_RIGHT  0x10
#define JOYPAD_LEFT   0x20
#define JOYPAD_UP     0x40
#define JOYPAD_DOWN   0x80

// Max: 4 game frames per screen frame, which is about 3.3x on Pokemon Red at
// 200 MHz (busy frames are limited by reading the 1 MiB ROM from flash)
const uint8_t SPEED_FRAMES[SPEEDS] = {1, 2, 4};
static const char *const SPEED_NAMES[SPEEDS] = {"1x", "2x", "Max"};

const char *const GREY_NAMES[GREY_STYLES] = {"Light", "Classic", "Dark", "Contrast"};
const uint8_t GREY_LEVELS[GREY_STYLES][4] = {
    {0, 2, 6, 16},
    {0, 4, 8, 16},
    {0, 6, 11, 16},
    {0, 3, 12, 16},
};

// ------------------------------------------------------------------ GB-resolution drawing
static void fill(uint8_t f[GB_H][WS_W], int x, int y, int w, int h, uint8_t shade) {
    for (int j = y; j < y + h; j++)
        if (j >= 0 && j < GB_H)
            for (int i = x; i < x + w; i++)
                if (i >= 0 && i < GB_W)
                    f[j][WS_EXT + i] = shade;
}

static int text_w(const char *s) { return (int)strlen(s) * (FONT_W + 1); }

static void text(uint8_t f[GB_H][WS_W], int x, int y, const char *s, uint8_t shade) {
    for (; *s; s++, x += FONT_W + 1) {
        int c = (unsigned char)*s;
        if (c < 32 || c > 126)
            c = '?';
        for (int r = 0; r < FONT_H; r++)
            for (int i = 0; i < FONT_W; i++)
                if (FONT[c - 32][r] >> (7 - i) & 1 && x + i >= 0 && x + i < GB_W && y + r >= 0 && y + r < GB_H)
                    f[y + r][WS_EXT + x + i] = shade;
    }
}

// ------------------------------------------------------------------ menu
enum { IT_VOLUME, IT_SPEED, IT_WIDE, IT_GREYS, IT_BATTERY, IT_RESET, IT_N };   // B / START / HOME tap close the menu
static int sel;
static bool reset_armed;
static char status[24];

void menu_open(void) {
    sel = IT_VOLUME;
    reset_armed = false;
    status[0] = 0;
}

void menu_status(const char *msg) { snprintf(status, sizeof status, "%s", msg); }

menu_action_t menu_input(uint8_t p) {
    if (!p)
        return MENU_NONE;
    if (p & (JOYPAD_UP | JOYPAD_DOWN)) {
        sel = (sel + (p & JOYPAD_UP ? IT_N - 1 : 1)) % IT_N;
        reset_armed = false;
        status[0] = 0;
        return MENU_NONE;
    }
    if (p & (JOYPAD_B | JOYPAD_START))
        return MENU_CLOSE;
    int dir = p & JOYPAD_LEFT ? -1 : (p & (JOYPAD_RIGHT | JOYPAD_A)) ? 1 : 0;
    switch (sel) {
    case IT_VOLUME: {                            // a slider: stops at the ends
        int v = settings.volume + (p & JOYPAD_LEFT ? -1 : p & JOYPAD_RIGHT ? 1 : 0);
        if (v < 0 || v > AUDIO_VOL_MAX || v == settings.volume)
            return MENU_NONE;
        settings.volume = (uint8_t)v;
        return MENU_CHANGED;
    }
    case IT_SPEED:
        if (!dir)
            return MENU_NONE;
        settings.speed = (uint8_t)((settings.speed + SPEEDS + dir) % SPEEDS);
        return MENU_CHANGED;
    case IT_WIDE:
        if (!dir)
            return MENU_NONE;
        settings.wide ^= 1;
        return MENU_CHANGED;
    case IT_GREYS:
        if (!dir)
            return MENU_NONE;
        settings.grey_style = (uint8_t)((settings.grey_style + GREY_STYLES + dir) % GREY_STYLES);
        return MENU_CHANGED;
    case IT_BATTERY:
        if (!dir)
            return MENU_NONE;
        settings.show_battery ^= 1;
        return MENU_CHANGED;
    case IT_RESET:
        if (!(p & JOYPAD_A))
            return MENU_NONE;
        if (reset_armed)
            return MENU_RESET;
        reset_armed = true;
        menu_status("A again: reset");
        return MENU_NONE;
    }
    return MENU_NONE;
}

void menu_draw(uint8_t f[GB_H][WS_W], float volts) {
    const int X = 12, Y = 14, W = 136, H = 116;
    fill(f, X, Y, W, H, 3);                       // 2 px black frame
    fill(f, X + 2, Y + 2, W - 4, H - 4, 0);

    text(f, X + 8, Y + 6, "Menu", 3);
    char v[24];
    if (status[0])
        snprintf(v, sizeof v, "%s", status);
    else
        snprintf(v, sizeof v, "%.2fV", (double)volts);
    text(f, X + W - 8 - text_w(v), Y + 6, v, 2);
    fill(f, X + 6, Y + 16, W - 12, 1, 2);

    static const char *const LABELS[IT_N] = {"Volume", "Speed", "Widescreen", "Greys", "Battery", "Reset game"};
    for (int i = 0; i < IT_N; i++) {
        int y = Y + 22 + i * 12;
        if (i == sel)
            text(f, X + 8, y, ">", 3);
        text(f, X + 16, y, LABELS[i], 3);
        if (i == IT_VOLUME) {                    // speaker, then a slider of AUDIO_VOL_MAX cells
            static const char *const ICON[7] = {"...#...", "..##.#.", "####..#", "####..#",
                                                "####..#", "..##.#.", "...#..."};
            int ix = X + W - 8 - AUDIO_VOL_MAX * 5 - 9;
            for (int r = 0; r < 7; r++)
                for (int c = 0; ICON[r][c]; c++)
                    if (ICON[r][c] == '#')
                        fill(f, ix + c, y + r, 1, 1, 3);
            for (int c = 0; c < AUDIO_VOL_MAX; c++) {
                int cx = X + W - 8 - (AUDIO_VOL_MAX - c) * 5 + 1;
                if (c < settings.volume)
                    fill(f, cx, y, 4, 7, 3);
                else {
                    fill(f, cx, y, 4, 7, 2);
                    fill(f, cx + 1, y + 1, 2, 5, 0);
                }
            }
            continue;
        }
        const char *val = i == IT_SPEED ? SPEED_NAMES[settings.speed]
                        : i == IT_WIDE ? (settings.wide ? "On" : "Off")
                        : i == IT_GREYS ? GREY_NAMES[settings.grey_style]
                        : i == IT_BATTERY ? (settings.show_battery ? "On" : "Off") : NULL;
        if (val) {
            snprintf(v, sizeof v, i == sel ? "<%s>" : "%s", val);
            text(f, X + W - 8 - text_w(v), y, v, 3);
        }
    }

    // swatch of the four shades in the current grey style
    int sy = Y + H - 16;
    for (int s = 0; s < 4; s++) {
        int sx = X + 16 + s * 28;
        fill(f, sx, sy, 24, 10, 3);
        fill(f, sx + 1, sy + 1, 22, 8, (uint8_t)s);
    }
}

// ------------------------------------------------------------------ side bar (screen resolution)
// opacity mask for the status canvas (same layout, 1 = draw over the game):
// every black dot plus a 1-dot halo, so the icon reads on any background
static uint8_t *mask;

static void opaque(int first, int x, int y) {
    if (mask && x >= first && y >= 0 && y < LCD_H)
        lcd_region_px(mask, first, x, y, true);
}

static void px(uint8_t *buf, int first, int x, int y, bool white) {
    if (x >= first && y >= 0 && y < LCD_H)
        lcd_region_px(buf, first, x, y, white);
    if (!white)
        for (int j = -1; j <= 1; j++)
            for (int i = -1; i <= 1; i++)
                opaque(first, x + i, y + j);
}

static void rect(uint8_t *buf, int first, int x, int y, int w, int h, bool white) {
    for (int i = x; i < x + w; i++)
        for (int j = y; j < y + h; j++)
            px(buf, first, i, j, white);
}

static void text2x(uint8_t *buf, int first, int x, int y, const char *s) {
    for (; *s; s++, x += 2 * (FONT_W + 1)) {
        int c = (unsigned char)*s;
        if (c < 32 || c > 126)
            c = '?';
        for (int r = 0; r < FONT_H; r++)
            for (int i = 0; i < FONT_W; i++)
                if (FONT[c - 32][r] >> (7 - i) & 1)
                    rect(buf, first, x + 2 * i, y + 2 * r, 2, 2, false);
    }
}

static void text1x(uint8_t *buf, int first, int x, int y, const char *s) {
    for (; *s; s++, x += FONT_W + 1) {
        int c = (unsigned char)*s;
        if (c < 32 || c > 126)
            c = '?';
        for (int r = 0; r < FONT_H; r++)
            for (int i = 0; i < FONT_W; i++)
                if (FONT[c - 32][r] >> (7 - i) & 1)
                    px(buf, first, x + i, y + r, false);
    }
}

static void text2x_centred(uint8_t *buf, int first, int n, int y, const char *s) {
    int w = (int)strlen(s) * 2 * (FONT_W + 1) - 2;
    text2x(buf, first, first + (n - w) / 2, y, s);
}

// charging bolt, 8 x 12, MSB = left
static const uint8_t BOLT[12] = {
    0x03, 0x06, 0x0C, 0x18, 0x30, 0x7F, 0xFE, 0x0C, 0x18, 0x30, 0x60, 0xC0,
};

void side_draw(uint8_t *buf, uint8_t *mask_buf, int first, int n, const side_t *s) {
    mask = NULL;
    rect(buf, first, first, 0, n, LCD_H, true);
    memset(mask_buf, 0, LCD_REGION_BYTES(n));
    mask = mask_buf;
    if (s->battery) {
        // body 26 x 14 with a 2 px outline, nub 3 x 6, in the top right corner
        int bx = first + n - 12 - 29, by = 8;
        for (int j = by - 1; j < by + 15; j++)    // the whole battery is opaque, interior too
            for (int i = bx - 1; i < bx + 30; i++)
                opaque(first, i, j);
        rect(buf, first, bx, by, 26, 14, false);
        rect(buf, first, bx + 2, by + 2, 22, 10, true);
        rect(buf, first, bx + 26, by + 4, 3, 6, false);
        int w = (18 * s->percent + 50) / 100;
        rect(buf, first, bx + 4, by + 4, w, 6, false);
        if (s->charging)
            for (int r = 0; r < 12; r++)
                for (int i = 0; i < 8; i++)
                    if (BOLT[r] >> (7 - i) & 1)
                        px(buf, first, bx - 12 + i, by + 1 + r, false);
    }
    if (s->msg) {                         // small, under the battery: inside Stretch's badge
        int w = (int)strlen(s->msg) * (FONT_W + 1) - 1;
        text1x(buf, first, first + n - 6 - w, 28, s->msg);
    }
}

// ------------------------------------------------------------------ boot logo
// "CAT BOY", a heavy slanted wordmark in the style of the Game Boy Color's
// GAME BOY logo, built by tools/mklogo.py.  Power-on animation in the
// spirit of that console's: the letters pop in one after another (growing
// past full size and settling, light grey -> grey -> black where the GBC
// splashes colour), a shine sweeps across, then it holds.
// generated by tools/mklogo.py
#define LOGO_W 119
#define LOGO_H 20
#define LOGO_LW 20                         // one letter's box (slant included)
#define LOGO_LETTERS 6
static const uint8_t LOGO_X[LOGO_LETTERS] = {0, 18, 36, 63, 81, 99};
static const uint32_t LOGO_BITS[LOGO_LETTERS][LOGO_H] = {   // bit LOGO_LW-1 = left
    {0x007E0, 0x01FF8, 0x03FFC, 0x07FFE, 0x0FFFC, 0x1F87E, 0x1F03E, 0x1F000, 0x3E000, 0x3E000, 0x3E000, 0x3E000, 0x7C000, 0x7C0F8, 0x7E1F8, 0x3FFF0, 0x7FFE0, 0x3FFC0, 0x1FF80, 0x07E00},   // C
    {0x007E0, 0x01FF8, 0x03FFC, 0x07FFE, 0x0FFFC, 0x1F87E, 0x1F03E, 0x1F03E, 0x3E07C, 0x3E07C, 0x3FFFC, 0x3FFFC, 0x7FFF8, 0x7FFF8, 0x7C0F8, 0x7C0F8, 0xF81F0, 0xF81F0, 0xF81F0, 0xF81F0},   // A
    {0x0FFFF, 0x0FFFF, 0x0FFFF, 0x0FFFF, 0x1FFFE, 0x00FC0, 0x00FC0, 0x00FC0, 0x01F80, 0x01F80, 0x01F80, 0x01F80, 0x03F00, 0x03F00, 0x03F00, 0x03F00, 0x07E00, 0x07E00, 0x07E00, 0x07E00},   // T
    {0x0FFE0, 0x0FFF8, 0x0FFFC, 0x0FFFC, 0x1F8FC, 0x1F07C, 0x1F07C, 0x1F8F8, 0x3FFF0, 0x3FFF0, 0x3FFF8, 0x3FFF8, 0x7E1F8, 0x7C0F8, 0x7C0F8, 0x7E1F0, 0xFFFE0, 0xFFFC0, 0xFFF80, 0xFFE00},   // B
    {0x007E0, 0x01FF8, 0x03FFC, 0x07FFE, 0x0FFFC, 0x1F87E, 0x1F03E, 0x1F03E, 0x3E07C, 0x3E07C, 0x3E07C, 0x3E07C, 0x7C0F8, 0x7C0F8, 0x7E1F8, 0x3FFF0, 0x7FFE0, 0x3FFC0, 0x1FF80, 0x07E00},   // O
    {0x0F81F, 0x0F81F, 0x0F81F, 0x0F81F, 0x1F03E, 0x1F03E, 0x1F03E, 0x1F87E, 0x3FFFC, 0x1FFF8, 0x0FFF0, 0x07FE0, 0x03F00, 0x03F00, 0x03F00, 0x03F00, 0x07E00, 0x07E00, 0x07E00, 0x07E00},   // Y
};

#define POP_START   10                   // frames: first letter
#define POP_EVERY   7                    // between letters
#define POP_LEN     12                   // one letter's pop
#define SHINE_START (POP_START + (LOGO_LETTERS - 1) * POP_EVERY + POP_LEN + 4)
#define SHINE_LEN   36
#define BOOT_FRAMES (SHINE_START + SHINE_LEN + 70)

static bool logo_bit(int i, int x, int y) {
    return x >= 0 && x < LOGO_LW && y >= 0 && y < LOGO_H && (LOGO_BITS[i][y] >> (LOGO_LW - 1 - x) & 1);
}

int boot_logo_pop(int frame) {
    int t = frame - POP_START;
    return t >= 0 && t % POP_EVERY == 0 && t / POP_EVERY < LOGO_LETTERS ? t / POP_EVERY : -1;
}

bool boot_logo_shine(int frame) { return frame == SHINE_START; }

bool boot_logo_frame(uint8_t f[GB_H][WS_W], int frame) {
    memset(f, 0, GB_H * WS_W);
    if (frame >= BOOT_FRAMES)
        return false;
    int left = (WS_W - LOGO_W) / 2, top = (GB_H - LOGO_H) / 2;
    for (int i = 0; i < LOGO_LETTERS; i++) {
        int t = frame - (POP_START + i * POP_EVERY);
        if (t < 0)
            continue;
        int bx = left + LOGO_X[i], cx2 = 2 * bx + LOGO_LW, cy2 = 2 * top + LOGO_H;   // centre, doubled
        if (t < POP_LEN) {
            // scale in 1/64: up to 80 (125%) over 8 frames, back to 64 over 4
            int k = t < 8 ? 10 * (t + 1) : 80 - 4 * (t - 7);
            uint8_t shade = t < 3 ? 1 : t < 7 ? 2 : 3;
            int hw = (LOGO_LW * k + 127) / 128 + 1, hh = (LOGO_H * k + 127) / 128 + 1;
            for (int y = cy2 / 2 - hh; y <= cy2 / 2 + hh; y++)
                for (int x = cx2 / 2 - hw; x <= cx2 / 2 + hw; x++) {
                    if (x < 0 || x >= WS_W || y < 0 || y >= GB_H)
                        continue;
                    // source = centre + (dest - centre) / scale
                    int sx = ((2 * x + 1 - cx2) * 64 / k + LOGO_LW * 2) / 2 - LOGO_LW / 2;
                    int sy = ((2 * y + 1 - cy2) * 64 / k + LOGO_H * 2) / 2 - LOGO_H / 2;
                    if (logo_bit(i, sx, sy))
                        f[y][x] = shade;
                }
            continue;
        }
        for (int y = 0; y < LOGO_H; y++)
            for (int x = 0; x < LOGO_LW; x++)
                if (logo_bit(i, x, y)) {
                    uint8_t shade = 3;
                    int s = frame - SHINE_START;
                    if (s >= 0 && s < SHINE_LEN) {          // diagonal band moving right
                        int band = -24 + (LOGO_W + 48) * s / SHINE_LEN;
                        int d = LOGO_X[i] + x + (LOGO_H - 1 - y) / 2 - band;
                        if (d < 0)
                            d = -d;
                        shade = d < 3 ? 1 : d < 6 ? 2 : 3;
                    }
                    f[top + y][bx + x] = shade;
                }
    }
    return true;
}
