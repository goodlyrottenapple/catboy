// Christmas demo:   nix run .#xmas
//
// The CAT BOY boot animation, then a snowy scene: "MERRY XMAS FROM SAM", a
// choir of cats sitting on a shelf, and one cat on the ground that's yours:
//
//   LEFT / RIGHT  walk            A        jump
//   B / UP        meow            SELECT   show / hide a QR code to the repo
//   HOME          the choir meows the Jingle Bells chorus (public domain, 1857),
//                 with the credits scrolling past
//
// Sound (src/xmas_audio.c): Game Boy-chip music and CC0 meow recordings,
// each meow pitched to the current chord.  The cat is "One Cat" by bowpixel
// (https://bowpixel.itch.io/one-cat), which may be used but not redistributed:
// it is not in the repo, the build converts firmware/assets/onecat/ into
// onecat.h (tools/mkonecat.py, assets/README.md).
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "audio.h"
#include "board.h"
#include "bootanim.h"
#include "font5x8.h"
#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "lcd.h"
#include "onecat.h"
#include "pico/stdlib.h"
#include "storage.h"
#include "xmas.h"
#include "xmas_audio.h"
#include "xmas_qr.h"

#define FRAME_US 16743                       // the audio player's frame (548 samples)

static const uint8_t BAYER[4][4] = {{0, 12, 3, 15}, {8, 4, 11, 7}, {2, 14, 1, 13}, {10, 6, 9, 5}};
static const uint8_t LEVEL[4] = {0, 5, 10, 16};     // black dots per 16: white, light, dark, black

// ================================================================== drawing
static void px(uint8_t *buf, int x, int y, bool white) {
    if (x >= 0 && x < LCD_W && y >= 0 && y < LCD_H)
        lcd_region_px(buf, 0, x, y, white);
}

static void shade_px(uint8_t *buf, int x, int y, int shade) { px(buf, x, y, BAYER[x & 3][y & 3] >= LEVEL[shade]); }

static void shade_rect(uint8_t *buf, int x, int y, int w, int h, int shade) {
    for (int i = x; i < x + w; i++)
        for (int j = y; j < y + h; j++)
            shade_px(buf, i, j, shade);
}

static int text_w(const char *s, int sc) { return ((int)strlen(s) * (FONT_W + 1) - 1) * sc; }

static void text(uint8_t *buf, int x, int y, const char *s, int sc, int shade) {
    for (; *s; s++, x += (FONT_W + 1) * sc) {
        if (x > LCD_W || x + FONT_W * sc < 0)
            continue;
        for (int r = 0; r < FONT_H; r++)
            for (int i = 0; i < FONT_W; i++)
                if (FONT[*s - 32][r] >> (7 - i) & 1)
                    shade_rect(buf, x + i * sc, y + r * sc, sc, sc, shade);
    }
}

static void text_centred(uint8_t *buf, int cx, int y, const char *s, int sc, bool shadow) {
    int x = cx - text_w(s, sc) / 2;
    if (shadow)
        text(buf, x + sc / 2 + 1, y + sc / 2 + 1, s, sc, 2);
    text(buf, x, y, s, sc, 3);
}

// a 32x32 frame of the cat, scaled; `light` greys the fill (not the outline)
// for the cats further back.  Sprite greys: ' ' '=' '-' '+' '#', white to black.
static void draw_cat_frame(uint8_t *buf, int frame, int x0, int y0, int scale, bool flip, bool light) {
    for (int v = 0; v < 32; v++)
        for (int u = 0; u < 32; u++) {
            char c = OC_FRAMES[frame][v][flip ? 31 - u : u];
            int lv;                                              // black dots per 16
            switch (c) {
            case ' ': lv = 0; break;
            case '=': lv = light ? 1 : 3; break;
            case '-': lv = light ? 3 : 6; break;
            case '+': lv = light ? 6 : 10; break;
            case '#': lv = 16; break;
            default: continue;
            }
            for (int i = 0; i < scale; i++)
                for (int j = 0; j < scale; j++) {
                    int x = x0 + u * scale + i, y = y0 + v * scale + j;
                    px(buf, x, y, BAYER[x & 3][y & 3] >= lv);
                }
        }
}

// ================================================================== scene
#define GROUND_Y 322                         // your cat's feet
#define SHELF_Y  174                         // the choir's shelf (top)
#define TITLE_Y  40                          // above the shelf
#define P_SCALE  4
#define C_SCALE  3
#define NCHOIR   4
static const int CHOIR_X[NCHOIR] = {40, 150, 290, 400};   // frame left edges (96 wide)

static void draw_scene(uint8_t *bg) {
    lcd_region_init(bg, 0, LCD_W);
    text_centred(bg, LCD_W / 2, TITLE_Y, "MERRY XMAS FROM SAM", 3, true);
    // the shelf: a plank across, with a little snow on it
    shade_rect(bg, 24, SHELF_Y, LCD_W - 48, 8, 2);
    shade_rect(bg, 24, SHELF_Y, LCD_W - 48, 1, 3);
    shade_rect(bg, 24, SHELF_Y + 8, LCD_W - 48, 1, 3);
    for (int x = 24; x < LCD_W - 24; x++) {
        int lump = (int)(2.5f + 2.0f * sinf(x * 0.11f) + 1.5f * sinf(x * 0.31f));
        shade_rect(bg, x, SHELF_Y - lump, 1, lump, 0);
        shade_px(bg, x, SHELF_Y - lump - 1, 3);
    }
    // snowy ground, gently lumpy
    for (int x = 0; x < LCD_W; x++) {
        int top = GROUND_Y + (int)(2.0f * sinf(x * 0.05f) + 1.2f * sinf(x * 0.17f));
        shade_px(bg, x, top, 3);
        shade_rect(bg, x, top + 1, 1, LCD_H - top - 1, 0);
        if ((x * 7) % 23 == 0)
            shade_px(bg, x, top + 4 + (x % 5), 1);
    }
}

// ================================================================== QR code (SELECT)
#define QR_SCALE 5
static void draw_qr(uint8_t *buf) {
    int qs = XMAS_QR_N * QR_SCALE, x0 = (LCD_W - qs) / 2, y0 = (LCD_H - qs) / 2 + 4, m = 10;
    shade_rect(buf, x0 - m - 2, y0 - m - 2, qs + 2 * m + 4, qs + 2 * m + 4, 3);   // a frame...
    shade_rect(buf, x0 - m, y0 - m, qs + 2 * m, qs + 2 * m, 0);                   // ...round a white quiet zone
    for (int y = 0; y < XMAS_QR_N; y++)
        for (int x = 0; x < XMAS_QR_N; x++)
            if (XMAS_QR[y] >> (XMAS_QR_N - 1 - x) & 1)
                shade_rect(buf, x0 + x * QR_SCALE, y0 + y * QR_SCALE, QR_SCALE, QR_SCALE, 3);
}

// ================================================================== snow
static struct { float x, y, v, ph; uint8_t big; } snow[48];
static uint32_t rng = 0x9e3779b9;
static float frand(void) {
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return (rng & 0xFFFFFF) / 16777216.0f;
}

static void snow_init(void) {
    for (unsigned i = 0; i < sizeof snow / sizeof snow[0]; i++) {
        snow[i].x = frand() * LCD_W;
        snow[i].y = frand() * LCD_H;
        snow[i].v = 0.25f + frand() * 0.5f;
        snow[i].ph = frand() * 6.28f;
        snow[i].big = frand() < 0.3f;
    }
}

static void snow_step_and_draw(uint8_t *buf, int frame) {
    for (unsigned i = 0; i < sizeof snow / sizeof snow[0]; i++) {
        snow[i].y += snow[i].v;
        float x = snow[i].x + 3.0f * sinf(frame * 0.03f + snow[i].ph);
        if (snow[i].y > GROUND_Y) {
            snow[i].y = -4;
            snow[i].x = frand() * LCD_W;
        }
        int xi = (int)x, yi = (int)snow[i].y;
        if (snow[i].big) {                                       // a little star of a flake
            px(buf, xi, yi, false);
            px(buf, xi - 1, yi, false);
            px(buf, xi + 1, yi, false);
            px(buf, xi, yi - 1, false);
            px(buf, xi, yi + 1, false);
        } else {
            px(buf, xi, yi, false);
            px(buf, xi + 1, yi + 1, false);
        }
    }
}

// ================================================================== music notes off a singing cat
static const char *const NOTE_GLYPH[2][10] = {
    {"...##...", "...#.#..", "...#..#.", "...#....", "...#....", ".###....", "####....", "####....", ".##.....", "........"},
    {"..######", "..#....#", "..#....#", "..#....#", "..#....#", ".##...##", "###..###", "###..###", ".#....#.", "........"},
};
static struct { float x, y, vx, vy; int life, glyph; } notes[24];

static void note_spawn(int x, int y, int k) {
    for (unsigned i = 0; i < sizeof notes / sizeof notes[0]; i++)
        if (notes[i].life <= 0) {
            notes[i].x = (float)x;
            notes[i].y = (float)y;
            notes[i].vx = (k % 2 ? 0.7f : -0.7f) * (0.5f + 0.25f * (k % 3));
            notes[i].vy = -0.9f - 0.15f * (k % 4);
            notes[i].life = 44;
            notes[i].glyph = k % 2;
            return;
        }
}

static void notes_step_and_draw(uint8_t *buf) {
    for (unsigned i = 0; i < sizeof notes / sizeof notes[0]; i++) {
        if (notes[i].life <= 0)
            continue;
        notes[i].x += notes[i].vx;
        notes[i].y += notes[i].vy;
        notes[i].vy += 0.015f;
        notes[i].life--;
        for (int r = 0; r < 10; r++)
            for (int c = 0; c < 8; c++)
                if (NOTE_GLYPH[notes[i].glyph][r][c] == '#')
                    shade_rect(buf, (int)notes[i].x + 2 * c, (int)notes[i].y + 2 * r, 2, 2, 3);
    }
}

// ================================================================== credits ticker (while the choir sings)
static const char CREDITS[] =
    "JINGLE CATS  *  CAT: \"ONE CAT\" BY BOWPIXEL  *  MEOWS: SKYMARY, LUKEY1028, POLTERKAIST, "
    "ESCOBARRB26 (FREESOUND, CC0)  *  SOUND: GAME BOY APU (MINIGB_APU)  *  JINGLE BELLS: "
    "J. PIERPONT, 1857  *  CATBOY: GITHUB.COM/GOODLYROTTENAPPLE/CATBOY  *  ";

// ================================================================== your cat
enum { S_IDLE, S_WALK, S_JUMP, S_LAND, S_MEOW };
static struct {
    float x, y, vy;                          // x: frame left; y: height above the ground
    int state, t, face;                      // t: frames in this state; face: +1 right, -1 left
} cat = {LCD_W / 2 - 64, 0, 0, S_IDLE, 0, 1};

static void cat_set(int s) {
    if (cat.state != s) {
        cat.state = s;
        cat.t = 0;
    }
}

static void cat_step(bool left, bool right, bool jump, bool meow) {
    float speed = 2.2f;
    bool ground = cat.y <= 0 && cat.state != S_JUMP;
    if (left != right) {
        cat.face = right ? 1 : -1;
        cat.x += cat.face * speed;
        if (cat.x < -24)
            cat.x = -24;
        if (cat.x > LCD_W - 104)
            cat.x = LCD_W - 104;
    }
    if (jump && ground) {
        cat_set(S_JUMP);
        cat.vy = 8.5f;
    }
    if (meow && ground) {
        xa_meow(0);
        cat_set(S_MEOW);
    }
    if (cat.state == S_JUMP) {
        if (cat.t >= 4) {                    // after a short crouch, fly
            cat.y += cat.vy;
            cat.vy -= 0.5f;
            if (cat.y <= 0) {
                cat.y = 0;
                cat_set(S_LAND);
            }
        }
    } else if (cat.state == S_LAND) {
        if (cat.t >= 4 * OC_LAND_N)
            cat_set(S_IDLE);
    } else if (cat.state == S_MEOW) {
        if (cat.t > 16 && xa_cat_level(0) < 0.05f)
            cat_set(S_IDLE);
        else if (left != right && cat.t > 6)
            cat_set(S_WALK);
    }
    if (cat.state == S_IDLE || cat.state == S_WALK)
        cat_set(left != right ? S_WALK : S_IDLE);
    cat.t++;
}

static int cat_frame(void) {
    switch (cat.state) {
    case S_WALK: return OC_WALK + cat.t / 4 % OC_WALK_N;
    case S_JUMP:                             // crouch, leap, in the air, falling
        return OC_JUMP + (cat.t < 4 ? 0 : cat.vy > 3 ? 1 : cat.vy > -2 ? 2 : 3);
    case S_LAND: return OC_LAND + (cat.t / 4 < OC_LAND_N ? cat.t / 4 : OC_LAND_N - 1);
    case S_MEOW: return OC_MEOW + (cat.t / 4 < OC_MEOW_N ? cat.t / 4 : OC_MEOW_N - 1);   // up on two legs
    default: return OC_IDLE + cat.t / 6 % OC_IDLE_N;
    }
}

// ================================================================== main
static bool down(uint pin) { return !gpio_get(pin); }

#ifndef CATBOY_WELCOME
int main(void) {
    static uint8_t bg[LCD_REGION_BYTES(LCD_W)] __attribute__((aligned(4)));
    static uint8_t fb[2][LCD_REGION_BYTES(LCD_W)] __attribute__((aligned(4)));
    stdio_init_all();
    static const uint8_t PINS[] = {PIN_BTN_UP, PIN_BTN_DOWN, PIN_BTN_LEFT, PIN_BTN_RIGHT,
                                   PIN_BTN_A, PIN_BTN_B, PIN_BTN_SELECT, PIN_BTN_HOME};
    for (unsigned i = 0; i < sizeof PINS; i++) {
        gpio_init(PINS[i]);
        gpio_pull_up(PINS[i]);
    }
    clock_configure_undivided(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS, clock_get_hz(clk_sys));
    settings_load();
    lcd_init(settings_lcd_hz(LCD_BAUD_SAFE));
    boot_anim_play(fb[0], fb[1]);
    xmas_run(fb, bg);
}
#endif

_Noreturn void xmas_run(uint8_t fb[2][LCD_REGION_BYTES(LCD_W)], uint8_t *bg) {
    int volume = settings.volume ? settings.volume : 8;
    draw_scene(bg);
    snow_init();
    xa_init();
    printf("xmas: %s\n", XMAS_QR_URL);

    static int16_t samples[2 * XA_SAMPLES];
    bool a_was = false, meow_was = false, sel_was = false, home_was = false, show_qr = false;
    int sing_frames[NCHOIR] = {0}, b = 0, ticker = 0;
    uint64_t next = time_us_64();
    for (int frame = 0;; frame++) {
        // ---- input
        bool a = down(PIN_BTN_A), meow = down(PIN_BTN_B) || down(PIN_BTN_UP);
        bool sel = down(PIN_BTN_SELECT), home = down(PIN_BTN_HOME);
        cat_step(down(PIN_BTN_LEFT), down(PIN_BTN_RIGHT), a && !a_was, meow && !meow_was && !show_qr);
        if (sel && !sel_was)
            show_qr = !show_qr;
        if (home && !home_was && !xa_jingling() && !show_qr) {
            xa_jingle();
            ticker = 0;
        }
        a_was = a;
        meow_was = meow;
        sel_was = sel;
        home_was = home;

        // ---- sound: paused (music and all) while the QR code is up
        if (show_qr) {
            audio_frame(NULL, XA_SAMPLES, volume);
        } else {
            xa_frame(samples);
            audio_frame(samples, XA_SAMPLES, volume);
        }
        for (int c = 0; c < NCHOIR; c++) {                       // notes off the singers
            bool singing = !show_qr && xa_cat_level(1 + c) > 0.12f;
            if (singing && sing_frames[c] % 14 == 0)
                note_spawn(CHOIR_X[c] + 40 + (c < 2 ? -10 : 10), SHELF_Y - 70, frame + c);
            sing_frames[c] = singing ? sing_frames[c] + 1 : 0;
        }
        if (!show_qr && cat.state == S_MEOW && cat.t % 14 == 8 && xa_cat_level(0) > 0.12f)
            note_spawn((int)cat.x + 64 + 30 * cat.face, GROUND_Y - (int)cat.y - 96, frame);

        // ---- picture, whenever the panel is free
        if (!lcd_busy()) {
            uint8_t *buf = fb[b];
            memcpy(buf, bg, LCD_REGION_BYTES(LCD_W));
            snow_step_and_draw(buf, frame);
            bool jingle = xa_jingling();
            if (jingle) {                                        // credits scroll along the top
                int w = text_w(CREDITS, 2) + 12;
                text(buf, LCD_W - (ticker % (w + LCD_W)), 8, CREDITS, 2, 3);
                if (!show_qr)
                    ticker += 2;
            }
            for (int c = 0; c < NCHOIR; c++) {                   // the choir, facing the middle
                bool singing = !show_qr && xa_cat_level(1 + c) > 0.08f;
                int f = singing ? OC_SING + (frame / 5 + c) % OC_SING_N : OC_SIT + (frame / 8 + 3 * c) % OC_SIT_N;
                int bob = !show_qr && xa_frames_since_beat() < 5 ? 2 : 0;   // a nod on the beat
                draw_cat_frame(buf, f, CHOIR_X[c], SHELF_Y - 32 * C_SCALE + bob + 3, C_SCALE, c >= 2, true);
            }
            draw_cat_frame(buf, cat_frame(), (int)cat.x, GROUND_Y - 32 * P_SCALE - (int)cat.y + 4, P_SCALE,
                           cat.face < 0, false);
            notes_step_and_draw(buf);
            if (show_qr)
                draw_qr(buf);
            lcd_send_async(buf, LCD_W);
            b ^= 1;
        }

        next += FRAME_US;
        int64_t ahead = (int64_t)(next - time_us_64());
        if (ahead > 0)
            sleep_us((uint64_t)ahead);
        else if (ahead < -100000)
            next = time_us_64();
    }
}
