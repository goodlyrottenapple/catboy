// Game Boy (DMG) emulator for the CatBoy handheld.
//
// Peanut-GB runs the game into the middle 160 columns of a 230-column frame
// (widescreen.c fills the 35 columns either side from Pokemon Red/Blue's map;
// other games, and other screens, leave them white).  The frame is scaled by
// 332/144 to 530 x 332, square pixels, leaving a 2-3 px border round the
// screen (the case's window edge may cover it); a GB pixel is 2 or 3 dots.
// The battery is a small badge over the top-right corner.
// The four shades are a 4x4 ordered dither on the screen grid (the grey style
// sets how many of the 16 dots are black per shade), so they stay even across
// the 2- and 3-pixel cells.
//
// Core 0 emulates, storing the raw 160 x 144 frame; core 1 turns each
// finished frame into panel lines and sends them by DMA while core 0 runs the
// next one (two GB frames, two panel buffers).  The bar right of the game
// shows the battery and save notices; it is sent only when it changes.
//
// Speed (menu): SPEED_FRAMES game frames per screen frame, only the last drawn.
//
// HOME: tap = START, hold = menu (pauses the game; ui.c).  Cart RAM (the
// game's own saves) goes to flash (storage.c) a second after the game stops
// writing it (each 4 KiB sector at most every 30 s), when the menu opens, and
// before a reset.  There are no save states: like a real Game Boy, only what
// the game itself saves survives a power cycle.
//
// The ROM is not part of the firmware: it is loaded on its own at flash
// offset 1 MiB (`nix run .#rom`).  ROMs up to 256 KiB are copied to RAM,
// larger ones (up to 1 MiB) are read from flash.
//
// USB serial (tools/keys.py): 'K' + JOYPAD_* mask (1 = pressed), 'M' = menu,
// 'B' = speaker test.

#include <stdio.h>
#include <string.h>

#include "audio.h"
#include "battery.h"
#include "font5x8.h"
#include "board.h"
#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/structs/powman.h"
#include "hardware/structs/qmi.h"
#include "hardware/structs/xip_ctrl.h"
#include "hardware/sync.h"
#include "hardware/vreg.h"
#include "lcd.h"
#include "pico/flash.h"
#include "pico/multicore.h"
#include "pico/stdlib.h"
#include "storage.h"
#include "ui.h"
#include "widescreen.h"
#ifdef CATBOY_WELCOME
#include "xmas.h"
#endif

// sound: minigb_apu (MIT, from Peanut-GB's examples) emulates the APU
#include "minigb_apu.h"
static struct minigb_apu_ctx apu;
#define APU_BUF_N 1100                   // >= AUDIO_SAMPLES_TOTAL (548 x 2; not a constant expression)
static audio_sample_t apu_buf[APU_BUF_N];
uint8_t audio_read(uint16_t addr) { return minigb_apu_audio_read(&apu, addr); }
void audio_write(uint16_t addr, uint8_t val) { minigb_apu_audio_write(&apu, addr, val); }

#define ENABLE_SOUND 1
#define ENABLE_LCD 1
#include "peanut_gb.h"

#ifndef CPU_KHZ
#define CPU_KHZ 266000                           // 1596 MHz VCO / 6; busy Game Boy frames need > 200
#endif
#ifndef LCD_BAUD
#define LCD_BAUD LCD_BAUD_SAFE                   // -> 8.33 MHz at clk_sys 200 MHz (lcd.h)
#endif

#define ROM_FLASH_OFFSET (1024 * 1024)
#define ROM_XIP          ((const uint8_t *)(XIP_BASE + ROM_FLASH_OFFSET))
#define ROM_MAX          (1024 * 1024)
#define ROM_RAM_MAX      (128 * 1024)   // ROMs come in powers of two: up to 128 KiB run from RAM

#define BORDER 2                                 // blank dots above and below the game
#define OUT_H  (LCD_H - 2 * BORDER)              // 332
#define GB_Y0  BORDER
#define OUT_W  (WS_W * OUT_H / LCD_HEIGHT)       // 530
#define GB_X0  ((LCD_W - OUT_W) / 2)             // 3: first panel line
// status canvas (battery, save error): drawn at screen resolution for panel
// lines SIDE_X0.., and its top-right corner (rows 0..39) copied over the game
#define SIDE_N      84
#define SIDE_X0     (LCD_W - SIDE_N)
#define BADGE_X0    (LCD_W - 56)
#define BADGE_BYTE0 ((LCD_H - 40) / 8)           // 37
_Static_assert(OUT_H >= 2 * LCD_HEIGHT && OUT_H <= 3 * LCD_HEIGHT, "render_line assumes 2 or 3 rows per GB line");
_Static_assert(OUT_W <= LCD_W, "image wider than the screen");

static uint8_t gx_cols[WS_W];                    // dots per frame column (2 or 3)
static bool ws_ok;                               // ROM has widescreen support
_Static_assert(LCD_WIDTH == GB_W && LCD_HEIGHT == GB_H, "ui.h frame size");

#define FRAME_US       16743                     // 70224 cycles at 4.194304 MHz
#define HOLD_US        500000                    // HOME held this long: menu
#define START_FRAMES   6                         // HOME tap: START held this many frames
#define AUTOSAVE_QUIET 1000000                   // cart RAM untouched this long: autosave
#define AUTOSAVE_RETRY 1000000                   // deferred sectors: look again this often
#define SECTOR_MIN_AGE 30000000                  // autosave rewrites a sector at most this often
#define BATTERY_EVERY  5000000
#define MSG_US         3000000
#define VOL_SHOW_US    1500000                   // volume bar in the badge after a change
#define VOL_SAVE_US    3000000                   // store the volume once it's been left alone

static uint8_t fb[2][LCD_REGION_BYTES(LCD_W)] __attribute__((aligned(4)));
static int back;                                 // panel buffer core 1 fills next (core 1 only)
static uint8_t gbfb[2][GB_H][WS_W];              // widened GB frames (shade in bits 1-0)
static int cur;                                  // GB frame core 0 draws into next
static volatile bool gbfb_busy[2];               // handed to core 1, not yet rendered
static volatile bool gbfb_zoom[2];               // letterboxed: show it zoomed (ws_letterbox)
static volatile uint32_t render_us;
static volatile uint32_t lcd_frames;             // frames sent to the panel (core 1)
static bool frame_drawn;                         // the PPU drew lines this frame (LCD on)

static uint8_t side_stage[LCD_REGION_BYTES(SIDE_N)] __attribute__((aligned(4)));   // core 0 draws here ...
static uint8_t side_tx[LCD_REGION_BYTES(SIDE_N)] __attribute__((aligned(4)));
static uint8_t mask_stage[LCD_REGION_BYTES(SIDE_N)];  // 1 = canvas covers the game
static uint8_t mask_tx[LCD_REGION_BYTES(SIDE_N)];      // ... core 1 copies and sends this
static volatile bool side_dirty;
static volatile bool badge_on;                   // something to show in the corner badge

static struct gb_s gb;
static const uint8_t *rom;
static size_t rom_size;
static uint8_t rom_ram[ROM_RAM_MAX] __attribute__((aligned(4)));
static uint8_t cart_ram[SAVE_MAX];
static size_t save_size;
static volatile bool cart_dirty;
static volatile uint64_t cart_write_t;
static volatile bool emu_error;

// 4x4 ordered dither on landscape coordinates: a dot is black when its
// threshold is below the shade's count of black dots (of 16)
static const uint8_t BAYER[4][4] = {             // [x & 3][y & 3]
    {0, 12, 3, 15}, {8, 4, 11, 7}, {2, 14, 1, 13}, {10, 6, 9, 5},
};
static inline bool dot_white(int x, int y, const uint8_t *levels, int shade) {
    return BAYER[x & 3][y & 3] >= levels[shade];
}

// ------------------------------------------------------------------ emulator callbacks
static uint8_t rom_read(struct gb_s *g, const uint_fast32_t addr) {
    (void)g;
    return rom[addr];
}

static uint8_t cart_ram_read(struct gb_s *g, const uint_fast32_t addr) {
    (void)g;
    return cart_ram[addr & (SAVE_MAX - 1)];
}

static void cart_ram_write(struct gb_s *g, const uint_fast32_t addr, const uint8_t val) {
    (void)g;
    uint8_t *p = &cart_ram[addr & (SAVE_MAX - 1)];
    if (*p != val) {
        *p = val;
        cart_dirty = true;
        cart_write_t = time_us_64();
    }
}

static void gb_error_cb(struct gb_s *g, const enum gb_error_e err, const uint16_t addr) {
    (void)g;
    printf("emulator error %d at 0x%04x\n", err, addr);
    emu_error = true;
}

static void draw_line(struct gb_s *g, const uint8_t *px, const uint_fast8_t ly) {
    memcpy(gbfb[cur][ly] + WS_EXT, px, LCD_WIDTH);
    frame_drawn = true;
    if (ws_ok)
        ws_line(g, ly, gbfb[cur][ly] + WS_EXT);
}

// ------------------------------------------------------------------ core 1: frames -> panel
typedef struct __attribute__((packed)) { uint16_t v; } u16_unaligned;

static void render_line(uint8_t *fbuf, const uint8_t *px, int ly, const uint8_t *levels) {
    // GB line ly covers landscape rows y0..y1-1 (2 or 3 of them) = panel
    // columns LCD_H-1-y: contiguous bits in each panel line, within the two
    // bytes at b.  Precompute those bits per (x phase, shade) as a
    // little-endian halfword (byte b low), then one 16-bit RMW per column.
    int y0 = GB_Y0 + (ly * OUT_H + LCD_HEIGHT - 1) / LCD_HEIGHT;
    int y1 = GB_Y0 + ((ly + 1) * OUT_H + LCD_HEIGHT - 1) / LCD_HEIGHT;
    int b = (LCD_H - 1 - (y1 - 1)) >> 3;
    uint16_t mask = 0, val[4][4] = {{0}};
    for (int y = y0; y < y1; y++) {
        int o = LCD_H - 1 - y - 8 * b;                  // bit offset from byte b, MSB first
        uint16_t bit = (uint16_t)(1u << ((o >> 3) * 8 + 7 - (o & 7)));
        mask |= bit;
        for (int xp = 0; xp < 4; xp++)
            for (int sh = 0; sh < 4; sh++)
                if (dot_white(xp, y, levels, sh))
                    val[xp][sh] |= bit;
    }
    uint16_t keep = (uint16_t)~mask;
    // at b = 41 the high byte is the next line's header (or the trailing dummy):
    // its keep bits are all 1 and its value 0, so it is rewritten unchanged
    uint8_t *p = fbuf + GB_X0 * LINE_BYTES + 2 + b;
    int xp = GB_X0 & 3;
    for (int gx = 0; gx < WS_W; gx++) {
        const uint16_t *v = &val[0][px[gx] & 3];
        for (int n = gx_cols[gx]; n; n--) {
            u16_unaligned *q = (u16_unaligned *)p;
            q->v = (q->v & keep) | v[xp * 4];
            xp = (xp + 1) & 3;
            p += LINE_BYTES;
        }
    }
}

// the status canvas's top-right corner over the game: only where the mask
// says (the icon and a 1-dot halo), the game shows through everywhere else.
// Over solid black (indoors, fades) the icon is drawn inverted instead, white
// on the black, so it needs no white box round it.
static void badge(uint8_t *fbuf) {
    bool black = true;                           // every masked dot black (0)?
    for (int x = BADGE_X0; x < GB_X0 + OUT_W && black; x++) {
        const uint8_t *d = fbuf + x * LINE_BYTES + 2;
        const uint8_t *m = mask_tx + (x - SIDE_X0) * LINE_BYTES + 2;
        for (int b = BADGE_BYTE0; b < LINE_BYTES - 2; b++)
            if (d[b] & m[b]) {
                black = false;
                break;
            }
    }
    uint8_t inv = black ? 0xFF : 0x00;
    for (int x = BADGE_X0; x < GB_X0 + OUT_W; x++) {
        uint8_t *d = fbuf + x * LINE_BYTES + 2;
        const uint8_t *s = side_tx + (x - SIDE_X0) * LINE_BYTES + 2;
        const uint8_t *m = mask_tx + (x - SIDE_X0) * LINE_BYTES + 2;
        for (int b = BADGE_BYTE0; b < LINE_BYTES - 2; b++)
            d[b] = (uint8_t)((d[b] & ~m[b]) | ((s[b] ^ inv) & m[b]));
    }
}

// zoomed letterbox (the intro): the centre 160 columns, rows WS_LB_ROW0..,
// scaled straight to the panel (about 3.3 dots per GB pixel both ways).
// Each byte of a panel line (8 dots down the screen) covers at most 4 source
// rows: per byte, a list of (row, bits), and the dither pattern of every
// shade per x phase, so a byte is a few lookups and masks.
#define ZOOM_BYTES (LCD_H / 8)
static uint8_t zoom_col[OUT_W];                  // source column per panel line
static struct { uint8_t row, bits; } zoom_seg[ZOOM_BYTES][4];
static uint8_t zoom_nseg[ZOOM_BYTES];
static uint8_t zoom_border[ZOOM_BYTES];          // bits outside the picture (white)
static uint8_t zoom_pat[GREY_STYLES][4][4][ZOOM_BYTES];   // [style][x & 3][shade][byte]

static void zoom_init(void) {
    for (int x = 0; x < OUT_W; x++) {
        int c = (x * LCD_WIDTH + LCD_WIDTH / 2) / OUT_W;
        zoom_col[x] = (uint8_t)(c < LCD_WIDTH ? c : LCD_WIDTH - 1);
    }
    for (int col = 0; col < LCD_H; col++) {      // bit col of a line: landscape y = LCD_H - 1 - col
        int b = col >> 3;
        uint8_t bit = (uint8_t)(0x80 >> (col & 7));
        int y = LCD_H - 1 - col, yy = y - GB_Y0;
        if (yy < 0 || yy >= OUT_H) {
            zoom_border[b] |= bit;
        } else {
            int r = WS_LB_ROW0 + (yy * LCD_WIDTH + LCD_WIDTH / 2) / OUT_W;
            if (r >= LCD_HEIGHT)
                r = LCD_HEIGHT - 1;
            int k = 0;
            while (k < zoom_nseg[b] && zoom_seg[b][k].row != r)
                k++;
            if (k == zoom_nseg[b]) {
                zoom_seg[b][k].row = (uint8_t)r;
                zoom_nseg[b]++;
            }
            zoom_seg[b][k].bits |= bit;
        }
        for (int g = 0; g < GREY_STYLES; g++)
            for (int xp = 0; xp < 4; xp++)
                for (int sh = 0; sh < 4; sh++)
                    if (dot_white(xp, y, GREY_LEVELS[g], sh))
                        zoom_pat[g][xp][sh][b] |= bit;
    }
}

static void render_zoom(uint8_t *fbuf, const uint8_t (*frm)[WS_W], int style) {
    for (int x = 0; x < OUT_W; x++) {
        int px = GB_X0 + x;
        const uint8_t (*pat)[ZOOM_BYTES] = zoom_pat[style][px & 3];
        int sx = WS_EXT + zoom_col[x];
        uint8_t *d = fbuf + px * LINE_BYTES + 2;
        for (int b = 0; b < ZOOM_BYTES; b++) {
            uint8_t v = zoom_border[b];
            for (int k = 0; k < zoom_nseg[b]; k++)
                v |= pat[frm[zoom_seg[b][k].row][sx] & 3][b] & zoom_seg[b][k].bits;
            d[b] = v;
        }
    }
}

// The case window has rounded corners (case/layout.scad: WIN_R 1.5 mm over a
// 0.127 mm pixel pitch = 11.8 dots) and covers 1 dot at each side
// (enclosure.scad WIN_TRIM_X), so 2 white dots show all round; the picture's
// corners are blanked white along a curve concentric with the window's,
// inset by those 2 dots: the white edge follows the window all the way round.
#define WIN_R_DOTS    11.8f
#define WIN_TRIM_DOTS 1.0f                       // window edge in from the panel's left/right edge
#define CORNER_INSET  2.0f                       // picture edge in from the window edge
#define CORNER_MAX    128                        // (byte, bits) entries
static struct { uint16_t off; uint8_t bits; } corner_px[CORNER_MAX];
static int corner_n;

static void corner_init(void) {
    float r = WIN_R_DOTS - CORNER_INSET;
    int span = (int)(WIN_TRIM_DOTS + WIN_R_DOTS) + 1;
    for (int cx = 0; cx < 2; cx++)
        for (int cy = 0; cy < 2; cy++)
            for (int i = 0; i < span; i++)
                for (int j = 0; j < span; j++) {
                    int x = cx ? LCD_W - 1 - i : i, y = cy ? LCD_H - 1 - j : j;
                    float dx = WIN_TRIM_DOTS + WIN_R_DOTS - (i + 0.5f), dy = WIN_R_DOTS - (j + 0.5f);
                    if (dx <= 0 || dy <= 0 || dx * dx + dy * dy <= r * r)
                        continue;
                    int col = LCD_H - 1 - y;
                    uint16_t off = (uint16_t)(x * LINE_BYTES + 2 + (col >> 3));
                    uint8_t bit = (uint8_t)(0x80 >> (col & 7));
                    int k = 0;
                    while (k < corner_n && corner_px[k].off != off)
                        k++;
                    if (k == corner_n) {
                        if (corner_n == CORNER_MAX)
                            continue;
                        corner_px[corner_n++].off = off;
                    }
                    corner_px[k].bits |= bit;
                }
}

static void corners(uint8_t *fbuf) {
    for (int k = 0; k < corner_n; k++)
        fbuf[corner_px[k].off] |= corner_px[k].bits;
}

// volume indicator, top left (SELECT + Up / Down): drawn onto the finished
// frame by core 1: a speaker and AUDIO_VOL_MAX cells on a white backing
static volatile int osd_volume = -1;             // -1: hidden

static void osd_rect(uint8_t *fbuf, int x, int y, int w, int h, bool white) {
    for (int i = x; i < x + w; i++)
        for (int j = y; j < y + h; j++)
            lcd_region_px(fbuf, 0, i, j, white);
}

static bool osd_white_at(const uint8_t *fbuf, int x, int y) {
    int col = LCD_H - 1 - y;
    return fbuf[x * LINE_BYTES + 2 + (col >> 3)] >> (7 - (col & 7)) & 1;
}

static void volume_osd(uint8_t *fbuf) {
    int v = osd_volume;
    if (v < 0)
        return;
    static const char *const SPEAKER[13] = {   // filled speaker, two waves
        ".......##.........", ".....####.....#...", "....#####.....##..", "#########......##.",
        "#########..##...##", "#########...##..##", "#########...##..##", "#########...##..##",
        "#########..##...##", "#########......##.", "....#####.....##..", ".....####.....#...",
        ".......##........."};
    const int x0 = 14, y0 = 10, iw = 18, ih = 13, cw = 3, gap = 1;   // clear of the rounded corner
    int bw = iw + 4 + AUDIO_VOL_MAX * (cw + gap) - gap;
    // over solid black (indoors, fades) draw it white on the black, no backing;
    // otherwise black on a white backing
    bool black = true;
    for (int x = x0 - 2; x < x0 + bw + 2 && black; x++)
        for (int y = y0 - 2; y < y0 + ih + 2; y++)
            if (osd_white_at(fbuf, x, y)) {
                black = false;
                break;
            }
    bool ink = black;                            // colour of the icon and cells (true = white)
    if (!black)
        osd_rect(fbuf, x0 - 2, y0 - 2, bw + 4, ih + 4, true);
    for (int r = 0; r < ih; r++)
        for (int c = 0; c < iw; c++)
            if (SPEAKER[r][c] == '#')
                lcd_region_px(fbuf, 0, x0 + c, y0 + r, ink);
    for (int c = 0; c < AUDIO_VOL_MAX; c++) {
        int cx = x0 + iw + 4 + c * (cw + gap);
        if (c < v)
            osd_rect(fbuf, cx, y0 + 1, cw, ih - 2, ink);
        else
            osd_rect(fbuf, cx, y0 + ih - 3, cw, 2, ink);    // empty: a stub at the bottom
    }
}

static void core1_main(void) {
    flash_safe_execute_core_init();              // core 0 may pause us to write flash
    int n = 0;
    for (;;) {
        while (!gbfb_busy[n])
            tight_loop_contents();
        __mem_fence_acquire();
        if (side_dirty) {                        // status canvas changed
            memcpy(side_tx, side_stage, sizeof side_tx);
            memcpy(mask_tx, mask_stage, sizeof mask_tx);
            side_dirty = false;
        }
        uint32_t t0 = time_us_32();
        const uint8_t *levels = GREY_LEVELS[settings.grey_style];
        if (gbfb_zoom[n])
            render_zoom(fb[back], (const uint8_t (*)[WS_W])gbfb[n], settings.grey_style);
        else
            for (int ly = 0; ly < LCD_HEIGHT; ly++)
                render_line(fb[back], gbfb[n][ly], ly, levels);
        gbfb_busy[n] = false;
        if (badge_on)
            badge(fb[back]);
        volume_osd(fb[back]);
        corners(fb[back]);
        render_us = time_us_32() - t0;
        lcd_send_async(fb[back], LCD_W);         // whole panel, so the border is rewritten white
        lcd_frames++;
        back ^= 1;
        n ^= 1;
    }
}

// hand gbfb[cur] to core 1 and move on to the other one
// The panel can be slower than the game (at 9 MHz a frame takes ~21 ms):
// if core 1 hasn't taken the last frame yet, this one is dropped and the next
// is drawn over it, so the game keeps its speed (and sound) while the display
// shows what it can.
static void present(void) {
    if (gbfb_busy[cur ^ 1])                      // core 1 still has the last one: drop this
        return;
    __mem_fence_release();
    gbfb_busy[cur] = true;
    cur ^= 1;
}

// ------------------------------------------------------------------ input
static const struct { uint8_t pin, bit; } BUTTONS[] = {
    {PIN_BTN_UP, JOYPAD_UP},       {PIN_BTN_DOWN, JOYPAD_DOWN}, {PIN_BTN_LEFT, JOYPAD_LEFT},
    {PIN_BTN_RIGHT, JOYPAD_RIGHT}, {PIN_BTN_A, JOYPAD_A},       {PIN_BTN_B, JOYPAD_B},
    {PIN_BTN_SELECT, JOYPAD_SELECT},
};

typedef struct {
    uint8_t held;                                // JOYPAD_* bits (no START from HOME)
    bool home_tap, home_hold, usb_menu;          // events this poll
} input_t;

static uint8_t usb_keys;
static uint64_t usb_keys_t;
static int usb_state;                            // 0 idle, 1 got 'K'
static bool home_down, home_used;
static uint64_t home_t;

static input_t read_input(void) {
    input_t in = {0};
    for (unsigned i = 0; i < sizeof BUTTONS / sizeof BUTTONS[0]; i++)
        if (!gpio_get(BUTTONS[i].pin))
            in.held |= BUTTONS[i].bit;

    uint64_t now = time_us_64();
    bool home = !gpio_get(PIN_BTN_HOME);
    if (home && !home_down) {
        home_t = now;
        home_used = false;
    } else if (home && !home_used && now - home_t >= HOLD_US) {
        in.home_hold = true;
        home_used = true;
    } else if (!home && home_down && !home_used) {
        in.home_tap = true;
    }
    home_down = home;

    int c;
    while ((c = getchar_timeout_us(0)) != PICO_ERROR_TIMEOUT) {
        if (usb_state == 1) {
            usb_keys = (uint8_t)c;
            usb_keys_t = now;
            usb_state = 0;
        } else if (c == 'K') {
            usb_state = 1;
        } else if (c == 'M') {
            in.usb_menu = true;
        } else if (c == 'B') {                   // speaker test
            audio_test();
        }
    }
    if (usb_keys && now - usb_keys_t > 500000)   // host went away: release
        usb_keys = 0;
    in.held |= usb_keys;
    return in;
}

// ------------------------------------------------------------------ boot animation
// power-on: the "CAT BOY" wordmark animation (ui.c) with its chime at the
// saved volume. Any button skips it.
static void boot_anim(void) {
    uint64_t next = time_us_64();
    for (int f = 0;; f++) {
        input_t in = read_input();
        if (in.held || in.home_tap || in.home_hold)
            break;
        if (!boot_logo_frame(gbfb[cur], f))
            break;
        int pop = boot_logo_pop(f);                  // a soft blip per letter, rising
        if (pop >= 0)
            audio_note(880 + 110 * (unsigned)pop, 6000, 0, 45, 15);
        if (boot_logo_shine(f)) {                    // a quick run into a ringing ding
            static const unsigned run[] = {1319, 1568, 2093};   // E6 G6 C7
            for (unsigned i = 0; i < 3; i++)
                audio_note(run[i], 9000, 70 * i, 70, 0);
            audio_note(2637, 12000, 210, 1400, 260);         // E7, fading
            audio_note(1319, 5000, 210, 1400, 300);          // E6 under it
        }
        audio_synth_frame(settings.volume);
#ifdef CATBOY_WELCOME
        // Keep core 1 parked until we know which program will own the panel.
        if (!lcd_busy()) {
            for (int y = 0; y < GB_H; y++)
                render_line(fb[0], gbfb[cur][y], y, GREY_LEVELS[settings.grey_style]);
            lcd_send_async(fb[0], LCD_W);
        }
#else
        gbfb_zoom[cur] = false;
        present();
#endif
        next += FRAME_US;
        int64_t ahead = (int64_t)(next - time_us_64());
        if (ahead > 0)
            sleep_us((uint64_t)ahead);
    }
}

#ifdef CATBOY_WELCOME
static void welcome(bool available, const char *label) {
    welcome_t menu = welcome_open(available);
    boot_anim();
    audio_pause();
    lcd_wait();
    printf("catboy: Merry Christmas / %s\n", label);
    bool redraw = true;
    for (;;) {
        if (redraw) {
            welcome_draw(fb[0], &menu, label);
            lcd_send_async(fb[0], LCD_W);
            lcd_wait();
        }
        bool game = menu.game;
        welcome_action_t action = welcome_input(&menu, read_input().held);
        redraw = game != menu.game;
        if (action != WELCOME_WAIT) {
            // Consume the selection so it cannot jump or start the game.
            do {
                sleep_ms(20);
            } while (read_input().held || home_down);
            if (action == WELCOME_CHRISTMAS) {
                // No emulation or flash writes in this mode. Reuse the small-ROM cache.
                _Static_assert(sizeof rom_ram >= LCD_REGION_BYTES(LCD_W), "Christmas background");
                xmas_run(fb, rom_ram);
            }
            lcd_region_init(fb[0], 0, LCD_W);
            memset(gbfb, 0, sizeof gbfb);
            return;
        }
        sleep_ms(15);
    }
}
#endif

// ------------------------------------------------------------------ status bar
static float bat_v;
static uint64_t bat_t, msg_until, vol_until;
static const char *msg;

static void side_update(bool force) {
    static side_t shown;
    static bool pending;
    uint64_t now = time_us_64();
    if (now - bat_t >= BATTERY_EVERY || force) {
        bat_v = battery_volts();
        bat_t = now;
    }
    if (msg && now >= msg_until)
        msg = NULL;
    side_t s;
    memset(&s, 0, sizeof s);                     // padding too: compared with memcmp
    s.battery = settings.show_battery;
    s.percent = battery_percent(bat_v);
    s.charging = battery_charging();
    s.msg = msg;
    if (memcmp(&s, &shown, sizeof s) != 0 || force)
        pending = true;
    if (pending && !side_dirty) {                // core 1 has sent the previous one
        side_draw(side_stage, mask_stage, SIDE_X0, SIDE_N, &s);
        badge_on = s.battery || s.msg;
        __mem_fence_release();
        side_dirty = true;
        shown = s;
        pending = false;
    }
}

static void notice(const char *m) {
    msg = m;
    msg_until = time_us_64() + MSG_US;
    side_update(false);
}

// min_age_us 0: everything now; otherwise sectors written recently wait.
// Silent unless it fails.
static int do_save(uint64_t min_age_us) {
    uint64_t t0 = time_us_64();
    bool deferred;
    cart_dirty = false;                          // writes during the save set it again
    int r = save_store(min_age_us, &deferred);
    if (r)
        printf("save: %d sector(s) written in %lu ms%s\n", r,
               (unsigned long)((time_us_64() - t0) / 1000), deferred ? ", some deferred" : "");
    if (r < 0)
        notice("SAVE ERR");
    if (deferred || r < 0)
        cart_dirty = true;
    return r;
}

// ------------------------------------------------------------------ menu
static uint8_t menu_bg[GB_H][GB_W];

static void run_menu(void) {
    audio_pause();
    memcpy(menu_bg, gbfb[cur ^ 1], sizeof menu_bg);   // last frame shown
    settings_t before = settings;
    menu_open();
    if (save_size && cart_dirty)                 // anything pending goes to flash now
        do_save(0);
    uint8_t last = 0xFF;                         // ignore whatever opened the menu
    for (;;) {
        input_t in = read_input();
        uint8_t pressed = in.held & ~last;
        last = in.held;
        if (in.home_tap || in.usb_menu)
            break;
        menu_action_t a = menu_input(pressed);
        if (a == MENU_CLOSE)
            break;
        if (a == MENU_RESET) {
            if (cart_dirty && save_size)
                do_save(0);
            gb_reset(&gb);
            minigb_apu_audio_init(&apu);
            break;
        }
        side_update(a == MENU_CHANGED);
        memcpy(gbfb[cur], menu_bg, sizeof menu_bg);
        menu_draw(gbfb[cur], bat_v);
        gbfb_zoom[cur] = false;                  // the menu is drawn at GB resolution
        present();
        sleep_ms(30);
    }
    if (memcmp(&before, &settings, sizeof settings) != 0)
        printf("settings: greys %s, battery %s, stored %s\n", GREY_NAMES[settings.grey_style],
               settings.show_battery ? "on" : "off", settings_store() ? "ok" : "FAILED");
    side_update(true);
}

// ------------------------------------------------------------------ setup
static void set_clock(uint32_t khz) {
    // ROMs > 256 KiB are read from flash while running: keep its clock <= ~75 MHz
    uint32_t t = qmi_hw->m[0].timing;
    uint32_t div = (t & QMI_M0_TIMING_CLKDIV_BITS) >> QMI_M0_TIMING_CLKDIV_LSB;
    uint32_t need = (khz + 74999) / 75000;
    if (need > div)
        qmi_hw->m[0].timing = (t & ~QMI_M0_TIMING_CLKDIV_BITS) | (need << QMI_M0_TIMING_CLKDIV_LSB);
    if (khz > 150000) {
        vreg_set_voltage(khz > 220000 ? VREG_VOLTAGE_1_20 : VREG_VOLTAGE_1_15);
        busy_wait_us_32(1000);
    }
    set_sys_clock_khz(khz, true);
    // SPI clock from clk_sys (the SDK leaves clk_peri on the 48 MHz USB PLL,
    // which only divides to 12 or 24 MHz)
    clock_configure_undivided(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS, khz * 1000);
}

// ------------------------------------------------------------------ charging screen
// The power switch isn't readable (with USB in, the power path ignores it), so:
// a real power-up (not a flash or RESET) while the charger is charging means
// USB was plugged in with the switch off, or a flat battery.  Show the battery
// filling instead of starting the game; any button carries on into the game.
static bool charge_boot(void) {
    if (!(powman_hw->chip_reset & (POWMAN_CHIP_RESET_HAD_POR_BITS | POWMAN_CHIP_RESET_HAD_BOR_BITS)))
        return false;
    for (int i = 0; i < 40; i++) {               // CHRG settles shortly after USB power arrives
        if (battery_charging())
            return true;
        sleep_ms(10);
    }
    return false;
}

static void cs_rect(uint8_t *buf, int x, int y, int w, int h, bool white) {
    for (int i = x; i < x + w; i++)
        for (int j = y; j < y + h; j++)
            if (i >= 0 && i < LCD_W && j >= 0 && j < LCD_H)
                lcd_region_px(buf, 0, i, j, white);
}

static void cs_text(uint8_t *buf, int cx, int y, const char *s, int sc) {
    int x = cx - ((int)strlen(s) * (FONT_W + 1) - 1) * sc / 2;
    for (; *s; s++, x += (FONT_W + 1) * sc)
        for (int r = 0; r < FONT_H; r++)
            for (int i = 0; i < FONT_W; i++)
                if (FONT[*s - 32][r] >> (7 - i) & 1)
                    cs_rect(buf, x + i * sc, y + r * sc, sc, sc, false);
}

// lightning bolt (unit polygon, scaled about its centre), drawn inverted
static void cs_bolt(uint8_t *buf, int cx, int cy, int sz) {
    static const float B[][2] = {{0.10f, -0.50f}, {-0.30f, 0.06f}, {-0.02f, 0.06f},
                                 {-0.12f, 0.50f}, {0.30f, -0.08f}, {0.02f, -0.08f}};
    const int n = sizeof B / sizeof B[0];
    for (int y = cy - sz / 2; y <= cy + sz / 2; y++)
        for (int x = cx - sz / 2; x <= cx + sz / 2; x++) {
            float px = (float)(x - cx) / sz, py = (float)(y - cy) / sz;
            bool in = false;
            for (int i = 0, j = n - 1; i < n; j = i++)
                if ((B[i][1] > py) != (B[j][1] > py) &&
                    px < (B[j][0] - B[i][0]) * (py - B[i][1]) / (B[j][1] - B[i][1]) + B[i][0])
                    in = !in;
            if (in) {
                int bit = lcd_region_px_get(buf, 0, x, y);
                lcd_region_px(buf, 0, x, y, !bit);
            }
        }
}

// While charging, the cell reads ~0.1 V above its resting voltage (the charge
// current through its internal resistance); take that off before estimating
#define CHARGE_RISE_V 0.12f

static void charge_screen(void) {
    const int BW = 200, BH = 100, T = 8, cx = LCD_W / 2, cy = LCD_H / 2 - 44;
    const int bx = cx - BW / 2 - 6, by = cy - BH / 2;
    float v = 0;
    for (int i = 0; i < 20; i++) {                   // the divider's filter cap settles after power-up
        v = battery_volts();
        sleep_ms(10);
    }
    int shown = -1;
    bool was_charging = true;
    for (;;) {
        bool charging = battery_charging();
        v += (battery_volts() - v) * 0.2f;           // smoothed
        if (charging != was_charging)
            shown = -1;                              // fresh estimate when charging starts or stops
        was_charging = charging;
        int pct;
        if (charging) {
            pct = battery_percent(v - CHARGE_RISE_V);
            if (pct > 99)
                pct = 99;                            // 100 % once the charger says so
            if (pct < shown)
                pct = shown;                         // never counts down while charging
        } else {
            pct = battery_percent(v);
            if (pct >= 95)
                pct = 100;
        }
        shown = pct;

        uint8_t *buf = fb[0];
        lcd_region_init(buf, 0, LCD_W);
        cs_rect(buf, bx, by, BW, BH, false);                          // body
        cs_rect(buf, bx + T, by + T, BW - 2 * T, BH - 2 * T, true);
        cs_rect(buf, bx + BW, cy - 22, 14, 44, false);                 // terminal
        cs_rect(buf, bx + 2 * T, by + 2 * T, (BW - 4 * T) * pct / 100, BH - 4 * T, false);
        if (charging)
            cs_bolt(buf, bx + BW / 2, cy, BH - 2 * T - 8);
        char line[8];
        snprintf(line, sizeof line, "%d%%", pct);
        cs_text(buf, cx, by + BH + 22, line, 6);
        cs_text(buf, cx, by + BH + 82, charging ? "CHARGING" : pct == 100 ? "CHARGED" : "NOT CHARGING", 3);
        cs_text(buf, cx, by + BH + 120, "PRESS A BUTTON TO PLAY", 2);
        corners(buf);
        lcd_send_async(buf, LCD_W);
        lcd_wait();
        for (int i = 0; i < 100; i++) {              // redraw every second, watching the buttons
            input_t in = read_input();
            if (in.held || in.home_tap || in.home_hold) {
                while (read_input().held || !gpio_get(PIN_BTN_HOME))
                    sleep_ms(10);                      // released: it shouldn't reach the game
                return;
            }
            sleep_ms(10);
        }
    }
}

static void pattern(uint8_t *buf) {              // shown when there's no ROM: the 4 shades
    for (int x = 0; x < OUT_W; x++)
        for (int y = 0; y < OUT_H; y++)
            lcd_region_px(buf, 0, GB_X0 + x, GB_Y0 + y,
                          dot_white(GB_X0 + x, GB_Y0 + y, GREY_LEVELS[1], x * 4 / OUT_W));
}

static size_t rom_size_from_header(const uint8_t *r) {
    uint8_t code = r[0x148];
    return code <= 8 ? (size_t)32768 << code : 0;
}

int main(void) {
    set_clock(CPU_KHZ);
    stdio_init_all();
    for (unsigned i = 0; i < sizeof BUTTONS / sizeof BUTTONS[0]; i++) {
        gpio_init(BUTTONS[i].pin);
        gpio_pull_up(BUTTONS[i].pin);
    }
    gpio_init(PIN_BTN_HOME);
    gpio_pull_up(PIN_BTN_HOME);
    battery_init();
    audio_init();
    settings_load();
    if (settings.grey_style >= GREY_STYLES)
        settings.grey_style = 1;
    if (settings.speed >= SPEEDS)
        settings.speed = 0;
    for (int x = 0; x < OUT_W; x++)
        gx_cols[x * WS_W / OUT_W]++;
    zoom_init();
    corner_init();

    lcd_init(settings_lcd_hz(LCD_BAUD));          // the board test can save a panel's clock
    // panel buffers span every line: the border dots are sent (white) each
    // frame, so nothing stray can stick there
    lcd_region_init(fb[0], 0, LCD_W);
    lcd_region_init(fb[1], 0, LCD_W);
    lcd_region_init(side_stage, SIDE_X0, SIDE_N);
    printf("reset reason %08lx\n", (unsigned long)powman_hw->chip_reset);
    if (charge_boot())
        charge_screen();

    extern char __flash_binary_end;
    if ((uintptr_t)&__flash_binary_end > XIP_BASE + FLASH_SAVE_HDR)
        printf("WARNING: firmware overlaps the save area\n");

    static const uint8_t logo[4] = {0xCE, 0xED, 0x66, 0x66};
    rom_size = rom_size_from_header(ROM_XIP);
    bool signature = memcmp(ROM_XIP + 0x104, logo, 4) == 0;
    bool have_rom = signature && rom_size && rom_size <= ROM_MAX;
#ifdef CATBOY_WELCOME
    // Disable the game row for invalid RAM sizes and Color-only cartridges.
    // Peanut-GB indexes a six-entry RAM-size table directly with byte 0x149.
    have_rom = have_rom && ROM_XIP[0x149] <= 5 && ROM_XIP[0x143] != 0xc0;
#endif
    if (have_rom && rom_size <= ROM_RAM_MAX) {
        memcpy(rom_ram, ROM_XIP, rom_size);
        rom = rom_ram;
    } else {
        rom = ROM_XIP;
    }

    enum gb_init_error_e err = GB_INIT_NO_ERROR;
    if (have_rom)
        err = gb_init(&gb, rom_read, cart_ram_read, cart_ram_write, gb_error_cb, NULL);
    char title[17] = {0};
    if (have_rom && err == GB_INIT_NO_ERROR)
        gb_get_rom_name(&gb, title);
#ifdef CATBOY_WELCOME
    bool available = have_rom && err == GB_INIT_NO_ERROR;
    const char *label = available ? (title[0] ? title : "Play cartridge")
                                  : (signature ? "Unsupported ROM" : "No ROM installed");
    welcome(available, label);
#else
    if (!have_rom || err != GB_INIT_NO_ERROR) {
        pattern(fb[0]);
        lcd_send_async(fb[0], LCD_W);
        for (;;) {
            printf("catboy: %s at flash 0x%08x; load one with `nix run .#rom -- game.gb`\n",
                   have_rom ? "bad ROM header" : "no ROM", XIP_BASE + ROM_FLASH_OFFSET);
            sleep_ms(2000);
        }
    }
#endif
    if (gb_get_save_size_s(&gb, &save_size) != 0)
        save_size = 0;
    save_attach(rom, cart_ram, save_size);       // after gb_init: it reads the MBC type
    gb_init_lcd(&gb, draw_line);
    minigb_apu_audio_init(&apu);
    if (AUDIO_SAMPLES_TOTAL > APU_BUF_N)
        panic("apu_buf too small");
    ws_ok = ws_supported(rom, rom_size);
    multicore_launch_core1(core1_main);
    side_update(true);
#ifndef CATBOY_WELCOME
    boot_anim();
#endif

    printf("%s: save RAM %u bytes\n", title, (unsigned)save_size);
    uint64_t next = time_us_64(), stat_t = next, last_try = 0;
    uint32_t frames = 0, game_frames = 0, emu_us = 0, emu_max = 0;
    uint32_t prof_run = 0, prof_apu = 0, prof_ws = 0;    // per-part timing for the stats
    xip_ctrl_hw->ctr_hit = 0; xip_ctrl_hw->ctr_acc = 0;
    int start_frames = 0;
    uint8_t suppress = 0;                        // buttons held when the menu closed
    uint8_t prev_held = 0;
    bool vol_dirty = false;
    uint64_t vol_t = 0;

    for (;;) {
        input_t in = read_input();
        if (in.home_hold || in.usb_menu) {
            run_menu();
            in = read_input();
            suppress = in.held;
            next = time_us_64();
        }
        if (in.home_tap)
            start_frames = START_FRAMES;
        // SELECT + Up / Down: volume (Up / Down don't reach the game while SELECT is held)
        uint8_t pressed = in.held & ~prev_held;
        prev_held = in.held;
        if (in.held & JOYPAD_SELECT) {
            int dv = pressed & JOYPAD_UP ? 1 : pressed & JOYPAD_DOWN ? -1 : 0;
            if (dv) {
                int v = settings.volume + dv;
                if (v >= 0 && v <= AUDIO_VOL_MAX) {
                    settings.volume = (uint8_t)v;
                    vol_dirty = true;
                    vol_t = time_us_64();
                }
                vol_until = time_us_64() + VOL_SHOW_US;
            }
            in.held &= (uint8_t)~(JOYPAD_UP | JOYPAD_DOWN);
        }
        osd_volume = time_us_64() < vol_until ? settings.volume : -1;
        if (vol_dirty && time_us_64() - vol_t >= VOL_SAVE_US) {
            settings_store();
            vol_dirty = false;
        }
        suppress &= in.held;
        uint8_t pad = (in.held & ~suppress) | (start_frames ? JOYPAD_START : 0);
        if (start_frames)
            start_frames--;
        gb.direct.joypad = (uint8_t)~pad;

        uint64_t t0 = time_us_64();
        int n = SPEED_FRAMES[settings.speed];
        frame_drawn = false;
        for (int k = 0; k < n; k++) {
            // frames that won't be shown skip the PPU's line drawing entirely
            gb.display.lcd_draw_line = k == n - 1 ? draw_line : NULL;
            uint32_t p0 = time_us_32();
            gb_run_frame(&gb);
            uint32_t p1 = time_us_32();
            minigb_apu_audio_callback(&apu, apu_buf);    // keeps the APU's timing, every frame
            uint32_t p2 = time_us_32();
            if (ws_ok)
                ws_tick(&gb);
            prof_run += p1 - p0; prof_apu += p2 - p1; prof_ws += time_us_32() - p2;
        }
        // sound at 1x; fast-forward plays silence (the APU keeps running)
        audio_frame(n == 1 ? apu_buf : NULL, AUDIO_SAMPLES, settings.volume);
        game_frames += (uint32_t)n;
        if (!frame_drawn)                        // LCD off: keep showing the last frame
            memcpy(gbfb[cur], gbfb[cur ^ 1], sizeof gbfb[cur]);
        uint32_t p3 = time_us_32();
        if (ws_ok) {
            ws_fill(&gb, rom, rom_size, gbfb[cur], settings.wide);
            gbfb_zoom[cur] = ws_letterbox((const uint8_t (*)[WS_W])gbfb[cur], settings.wide);
        } else
            for (int y = 0; y < GB_H; y++) {     // sides white
                memset(gbfb[cur][y], 0, WS_EXT);
                memset(gbfb[cur][y] + WS_EXT + LCD_WIDTH, 0, WS_EXT);
            }
        prof_ws += time_us_32() - p3;
        uint32_t dt = (uint32_t)(time_us_64() - t0);
        emu_us += dt;
        if (dt > emu_max)
            emu_max = dt;
        present();

        if (emu_error)
            for (;;) sleep_ms(1000);

        uint64_t now = time_us_64();
        if (save_size && cart_dirty && now - cart_write_t >= AUTOSAVE_QUIET && now - last_try >= AUTOSAVE_RETRY) {
            do_save(SECTOR_MIN_AGE);
            last_try = now = time_us_64();
        }
        side_update(false);

        frames++;
        next += FRAME_US;
        int64_t ahead = (int64_t)(next - time_us_64());
        if (ahead > 0) {
            sleep_us((uint64_t)ahead);
        } else if (ahead < -100000) {            // far behind: don't try to catch up
            next = time_us_64();
        }

        if (time_us_64() - stat_t >= 2000000) {
            now = time_us_64();
            static uint32_t lcd_last;
            uint32_t lf = lcd_frames;
            printf("%s: %.1f fps (display %.1f), game speed %.2fx, render %lu us (core 1), emu %lu us/frame avg, %lu max, lcd %.2f MHz, VBAT %.2f V\n",
                   title, frames * 1e6 / (double)(now - stat_t), (lf - lcd_last) * 1e6 / (double)(now - stat_t),
                   game_frames * 1e6 / (double)(now - stat_t) / 59.7275,
                   (unsigned long)render_us,
                   (unsigned long)(emu_us / frames), (unsigned long)emu_max, lcd_baud() / 1e6, (double)bat_v);
            {   // where the frame time goes (see README: performance)
                uint32_t hit = xip_ctrl_hw->ctr_hit, acc = xip_ctrl_hw->ctr_acc;
                printf("  prof: cpu %lu apu %lu ws %lu us/frame, xip %lu acc/frame, %.1f%% hit\n",
                       (unsigned long)(prof_run / frames), (unsigned long)(prof_apu / frames), (unsigned long)(prof_ws / frames),
                       (unsigned long)(acc / frames), acc ? 100.0 * hit / acc : 0.0);
                xip_ctrl_hw->ctr_hit = 0; xip_ctrl_hw->ctr_acc = 0;
                prof_run = prof_apu = prof_ws = 0;
            }
            stat_t = now;
            lcd_last = lf;
            frames = game_frames = emu_us = emu_max = 0;
        }
    }
}
