// The "CAT BOY" power-on animation and chime for core-0 programs (bootanim.h).
#include "bootanim.h"

#include <stdbool.h>
#include <string.h>

#include "audio.h"
#include "board.h"
#include "hardware/gpio.h"
#include "lcd.h"
#include "pico/stdlib.h"
#include "storage.h"
#include "ui.h"

static bool any_button(void) {
    static const uint8_t PINS[] = {PIN_BTN_UP, PIN_BTN_DOWN, PIN_BTN_LEFT, PIN_BTN_RIGHT,
                                   PIN_BTN_A, PIN_BTN_B, PIN_BTN_SELECT, PIN_BTN_HOME};
    for (unsigned i = 0; i < sizeof PINS; i++)
        if (!gpio_get(PINS[i]))
            return true;
    return false;
}

// The emulator's power-on logo (ui.c) with its chime (audio.c), drawn as the
// emulator draws a Game Boy frame: 230 x 144 scaled to 530 x 332, the shades
// dithered.  The panel takes longer than a frame to send, so every frame the
// panel is free for is shown; the sound runs at the full frame rate.
#define ANIM_FRAME_US 16743
#define ANIM_OUT_H    (LCD_H - 4)
#define ANIM_OUT_W    (WS_W * ANIM_OUT_H / GB_H)
#define ANIM_X0       ((LCD_W - ANIM_OUT_W) / 2)
#define ANIM_Y0       2

static void anim_render(uint8_t *buf, uint8_t f[GB_H][WS_W], const uint8_t *levels) {
    static const uint8_t BAYER[4][4] = {{0, 12, 3, 15}, {8, 4, 11, 7}, {2, 14, 1, 13}, {10, 6, 9, 5}};   // as the emulator
    static uint8_t gy[ANIM_OUT_H];
    if (!gy[ANIM_OUT_H - 1])
        for (int y = 0; y < ANIM_OUT_H; y++)
            gy[y] = (uint8_t)(y * GB_H / ANIM_OUT_H);
    lcd_region_init(buf, 0, LCD_W);
    for (int x = 0; x < ANIM_OUT_W; x++) {
        int lx = ANIM_X0 + x, gx = x * WS_W / ANIM_OUT_W;
        for (int y = 0; y < ANIM_OUT_H; y++) {
            int ly = ANIM_Y0 + y;
            if (BAYER[lx & 3][ly & 3] < levels[f[gy[y]][gx]])
                lcd_region_px(buf, 0, lx, ly, false);
        }
    }
}

int boot_anim_play(uint8_t *buf0, uint8_t *buf1) {
    static uint8_t frame_buf[GB_H][WS_W];
    int vol = settings.volume ? settings.volume : 8;      // it's a speaker test too: never silent
    const uint8_t *levels = GREY_LEVELS[settings.grey_style < GREY_STYLES ? settings.grey_style : 1];
    audio_init();
    uint8_t *bufs[2] = {buf0, buf1};
    int b = 0, shown = 0;
    uint64_t next = time_us_64();
    for (int f = 0; boot_logo_frame(frame_buf, f); f++) {
        if (any_button())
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
        audio_synth_frame(vol);
        if (!lcd_busy()) {
            anim_render(bufs[b], frame_buf, levels);
            lcd_send_async(bufs[b], LCD_W);
            b ^= 1;
            shown++;
        }
        next += ANIM_FRAME_US;
        int64_t ahead = (int64_t)(next - time_us_64());
        if (ahead > 0)
            sleep_us((uint64_t)ahead);
    }
    for (int i = 0; i < 90 && !any_button(); i++) {  // let the ding ring out
        audio_synth_frame(vol);
        sleep_us(ANIM_FRAME_US);
    }
    lcd_wait();
    audio_pause();
    return shown;
}
