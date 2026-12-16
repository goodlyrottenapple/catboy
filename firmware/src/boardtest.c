// Board test for a freshly assembled handheld:   nix run .#boardtest
// (a blank board starts in BOOTSEL, so it loads like the emulator; put the
// emulator back afterwards with nix run .#flash)
//
//   boot     the emulator's "CAT BOY" logo animation and chime (any button skips)
//   display  power-on: full-screen patterns (white, black, 1-dot checker,
//            grey ramp) ~1 s each; hold HOME 1 s to repeat;
//            HOME + Up / Down steps the display's SPI clock (12.5 .. 2 MHz),
//            saved in the settings sector (the emulator uses it too)
//   buttons  a box per button: filled while pressed, thick once seen;
//            "9/9" = every switch works
//   speaker  the boot chime, a note per button press
//   battery  voltage, rough %, charging (TP4054 CHRG)
//   Wi-Fi    powers the ESP-12F, asks for AT and its version, powers it off
// Everything is also printed over USB serial.
#include <stdio.h>
#include <string.h>

#include "audio.h"
#include "battery.h"
#include "board.h"
#include "font5x8.h"
#include "hardware/clocks.h"
#include "hardware/gpio.h"
#include "hardware/pwm.h"
#include "hardware/spi.h"
#include "hardware/uart.h"
#include "lcd.h"
#include "storage.h"
#include "ui.h"
#include "pico/stdlib.h"

// ESP-12F (AT firmware) on UART1
#define WIFI_UART    uart1
#define PIN_WIFI_TX  24
#define PIN_WIFI_RX  25
#define PIN_WIFI_EN  8
#define PIN_WIFI_IO0 22

static uint8_t fb[LCD_REGION_BYTES(LCD_W)] __attribute__((aligned(4)));
static uint8_t fb2[LCD_REGION_BYTES(LCD_W)] __attribute__((aligned(4)));   // boot animation: send one, draw the other

// ------------------------------------------------------------------ drawing
static void clear(bool white) {
    lcd_region_init(fb, 0, LCD_W);
    if (!white)
        for (int x = 0; x < LCD_W; x++)
            memset(fb + x * LINE_BYTES + 2, 0x00, LINE_BYTES - 2);
}

static void px(int x, int y, bool white) {
    if (x >= 0 && x < LCD_W && y >= 0 && y < LCD_H)
        lcd_region_px(fb, 0, x, y, white);
}

static void rect(int x, int y, int w, int h, bool white) {
    for (int i = x; i < x + w; i++)
        for (int j = y; j < y + h; j++)
            px(i, j, white);
}

static void frame(int x, int y, int w, int h, int t, bool white) {
    rect(x, y, w, t, white);
    rect(x, y + h - t, w, t, white);
    rect(x, y, t, h, white);
    rect(x + w - t, y, t, h, white);
}

static int text_w(const char *s, int scale) { return (int)strlen(s) * (FONT_W + 1) * scale; }

static void text(int x, int y, const char *s, int scale, bool white) {
    for (; *s; s++, x += (FONT_W + 1) * scale) {
        int c = (unsigned char)*s;
        if (c < 32 || c > 126)
            c = '?';
        for (int r = 0; r < FONT_H; r++)
            for (int i = 0; i < FONT_W; i++)
                if (FONT[c - 32][r] >> (7 - i) & 1)
                    rect(x + i * scale, y + r * scale, scale, scale, white);
    }
}

// display SPI clock: HOME + Up / Down steps through these (each lands on the
// fastest clk_peri / even divider at or below it: 10.72 -> 150/14, not 150/16)
static const uint32_t LCD_SPEEDS[] = {12500000, 10720000, 9400000, 8340000, 7500000, 6250000,
                                      5000000, 4000000, 3000000, 2000000};
#define NSPEEDS (int)(sizeof LCD_SPEEDS / sizeof LCD_SPEEDS[0])
static float lcd_fps;

static void show(void) {
    lcd_send_async(fb, LCD_W);
    lcd_wait();
}

// ------------------------------------------------------------------ boot animation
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

static bool any_button(void);

static void boot_anim(void) {
    static uint8_t frame_buf[GB_H][WS_W];
    int vol = settings.volume ? settings.volume : 8;      // it's a speaker test too: never silent
    const uint8_t *levels = GREY_LEVELS[settings.grey_style < GREY_STYLES ? settings.grey_style : 1];
    audio_init();
    uint8_t *bufs[2] = {fb, fb2};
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
    printf("boot animation: %d panel frames\n", shown);
}

// ------------------------------------------------------------------ sound
static unsigned spk_slice, spk_chan;
static absolute_time_t tone_end;
static bool tone_on;

static void tone(unsigned f, unsigned ms) {
    const unsigned wrap = 9999;
    pwm_set_clkdiv(spk_slice, (float)clock_get_hz(clk_sys) / ((float)f * (wrap + 1)));
    pwm_set_wrap(spk_slice, wrap);
    pwm_set_chan_level(spk_slice, spk_chan, (wrap + 1) / 4);   // 25 %: modest current
    pwm_set_enabled(spk_slice, true);
    tone_end = make_timeout_time_ms(ms);
    tone_on = true;
}

static void tone_poll(void) {
    if (tone_on && time_reached(tone_end)) {
        pwm_set_chan_level(spk_slice, spk_chan, 0);            // 0: Q2 off, no current
        tone_on = false;
    }
}

// ------------------------------------------------------------------ buttons
static const struct { uint8_t pin; const char *name; unsigned note; int x, y, w, h; } BTN[] = {
    {PIN_BTN_UP,     "U",      523,  80, 170, 44, 44},
    {PIN_BTN_DOWN,   "D",      587,  80, 262, 44, 44},
    {PIN_BTN_LEFT,   "L",      659,  34, 216, 44, 44},
    {PIN_BTN_RIGHT,  "R",      698, 126, 216, 44, 44},
    {PIN_BTN_A,      "A",      784, 452, 200, 52, 52},
    {PIN_BTN_B,      "B",      880, 388, 246, 52, 52},
    {PIN_BTN_SELECT, "SELECT", 988, 196, 290, 90, 30},
    {PIN_BTN_HOME,   "HOME",  1047, 298, 290, 90, 30},
};
#define NBTN (int)(sizeof BTN / sizeof BTN[0])

static bool any_button(void) {
    for (int i = 0; i < NBTN; i++)
        if (!gpio_get(BTN[i].pin))
            return true;
    return false;
}

// ------------------------------------------------------------------ Wi-Fi
static char wifi_status[48] = "not tested";

static bool esp_wait(const char *want, char *line_out, size_t n, uint32_t ms) {
    char line[96];
    size_t len = 0;
    absolute_time_t end = make_timeout_time_ms(ms);
    while (!time_reached(end)) {
        if (!uart_is_readable(WIFI_UART))
            continue;
        char c = (char)uart_getc(WIFI_UART);
        if (c == '\n') {
            line[len] = 0;
            if (line_out && strncmp(line, "AT version:", 11) == 0)
                snprintf(line_out, n, "%s", line + 11);
            if (strstr(line, want))
                return true;
            len = 0;
        } else if (c != '\r' && len < sizeof line - 1) {
            line[len++] = c;
        }
    }
    return false;
}

static void wifi_test(void) {
    gpio_init(PIN_WIFI_IO0);                 // high: run from the module's flash
    gpio_set_dir(PIN_WIFI_IO0, GPIO_OUT);
    gpio_put(PIN_WIFI_IO0, 1);
    gpio_init(PIN_WIFI_EN);
    gpio_set_dir(PIN_WIFI_EN, GPIO_OUT);
    gpio_put(PIN_WIFI_EN, 0);
    uart_init(WIFI_UART, 115200);
    gpio_set_function(PIN_WIFI_TX, GPIO_FUNC_UART);
    gpio_set_function(PIN_WIFI_RX, GPIO_FUNC_UART);
    sleep_ms(100);
    gpio_put(PIN_WIFI_EN, 1);
    esp_wait("ready", NULL, 0, 3000);
    char ver[40] = "";
    bool ok = false;
    for (int i = 0; i < 2 && !ok; i++) {
        uart_puts(WIFI_UART, "AT\r\n");
        ok = esp_wait("OK", NULL, 0, 500);
    }
    if (ok) {
        uart_puts(WIFI_UART, "AT+GMR\r\n");
        esp_wait("OK", ver, sizeof ver, 1000);
        char *p = strchr(ver, '(');          // "1.1.0.0(May 11 2016...)": keep the number
        if (p)
            *p = 0;
        snprintf(wifi_status, sizeof wifi_status, "OK, AT %s", ver[0] ? ver : "?");
    } else {
        snprintf(wifi_status, sizeof wifi_status, "NO ANSWER");
    }
    gpio_put(PIN_WIFI_EN, 0);                // off again
    printf("wifi: %s\n", wifi_status);
}

// ------------------------------------------------------------------ display patterns
static void patterns(void) {
    clear(true);  show(); sleep_ms(1000);                       // all white
    clear(false); show(); sleep_ms(1000);                       // all black
    clear(true);                                                // 1-dot checkerboard
    for (int x = 0; x < LCD_W; x++)
        for (int y = 0; y < LCD_H; y++)
            if ((x + y) & 1)
                px(x, y, false);
    show(); sleep_ms(1200);
    clear(true);                                                // grey ramp: 0..16 of 16 dots black
    static const uint8_t BAYER[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
    for (int x = 0; x < LCD_W; x++) {
        int level = x * 17 / LCD_W;
        for (int y = 0; y < LCD_H; y++)
            if (BAYER[x & 3][y & 3] < level)
                px(x, y, false);
    }
    show(); sleep_ms(1200);
}

// ------------------------------------------------------------------ main screen
static void draw(bool down[], bool seen[], float v, bool chg, int combo) {
    clear(true);
    text(16, 12, "CAT BOY BOARD TEST", 3, false);
    rect(16, 42, LCD_W - 32, 2, false);
    char line[64];
    snprintf(line, sizeof line, "Battery %.2f V  %d%%  %s", (double)v, battery_percent(v), chg ? "CHARGING" : "");
    text(16, 56, line, 2, false);
    snprintf(line, sizeof line, "Wi-Fi   %s", wifi_status);
    text(16, 78, line, 2, false);
    int n = 0;
    for (int i = 0; i < NBTN; i++)
        n += seen[i];
    snprintf(line, sizeof line, "Buttons %d/%d %s", n, NBTN, n == NBTN ? "ALL OK" : "press each one");
    text(16, 100, line, 2, false);
    snprintf(line, sizeof line, "Display %.2f MHz  %.0f fps", lcd_baud() / 1e6, (double)lcd_fps);
    if (combo)                                   // inverted while HOME + Up / Down is in use
        rect(12, 119, text_w(line, 2) + 6, 22, false);
    text(16, 122, line, 2, combo != 0);
    text(16, 144, "Each press plays a note. Hold HOME 1 s: patterns. HOME + Up/Down: display clock.", 1, false);
    for (int i = 0; i < NBTN; i++) {
        int x = BTN[i].x, y = BTN[i].y, w = BTN[i].w, h = BTN[i].h;
        if (down[i])
            rect(x, y, w, h, false);
        else
            frame(x, y, w, h, seen[i] ? 4 : 1, false);
        int s = strlen(BTN[i].name) > 1 ? 2 : 3;
        text(x + (w - text_w(BTN[i].name, s)) / 2, y + (h - FONT_H * s) / 2, BTN[i].name, s, down[i]);
    }
}

int main(void) {
    stdio_init_all();
    for (int i = 0; i < NBTN; i++) {
        gpio_init(BTN[i].pin);
        gpio_pull_up(BTN[i].pin);
    }
    battery_init();
    gpio_init(PIN_SPEAKER);
    gpio_set_function(PIN_SPEAKER, GPIO_FUNC_PWM);
    spk_slice = pwm_gpio_to_slice_num(PIN_SPEAKER);
    spk_chan = pwm_gpio_to_channel(PIN_SPEAKER);
    pwm_set_chan_level(spk_slice, spk_chan, 0);

    // clk_peri from clk_sys, as the emulator does, then the panel's safe SCLK
    clock_configure_undivided(clk_peri, 0, CLOCKS_CLK_PERI_CTRL_AUXSRC_VALUE_CLK_SYS, clock_get_hz(clk_sys));
    settings_load();
    lcd_init(settings_lcd_hz(LCD_BAUD_SAFE));
    printf("boardtest: lcd %.2f MHz\n", lcd_baud() / 1e6);
    boot_anim();                                 // the logo and its chime (the speaker test)
    patterns();
    wifi_test();

    bool down[NBTN] = {0}, seen[NBTN] = {0};
    uint64_t home_t = 0, stat_t = 0, fps_t = time_us_64();
    int speed = 0, fps_n = 0;
    uint32_t want = settings_lcd_hz(LCD_BAUD_SAFE);      // start where the emulator runs
    while (speed < NSPEEDS - 1 && LCD_SPEEDS[speed] > want)
        speed++;
    bool speed_dirty = false;                    // saved 2 s after the last change
    uint64_t speed_t = 0;
    bool combo_used = false;                     // HOME took part in HOME + Up / Down this hold
    for (;;) {
        bool home = !gpio_get(PIN_BTN_HOME);
        int combo = 0;
        for (int i = 0; i < NBTN; i++) {
            bool d = !gpio_get(BTN[i].pin);
            bool arrow = BTN[i].pin == PIN_BTN_UP || BTN[i].pin == PIN_BTN_DOWN;
            if (home && arrow) {                 // HOME + Up / Down: display clock, not a button test
                if (d && !down[i]) {
                    int s2 = speed + (BTN[i].pin == PIN_BTN_UP ? -1 : 1);
                    if (s2 >= 0 && s2 < NSPEEDS) {
                        speed = s2;
                        uint32_t hz = spi_set_baudrate(LCD_SPI, LCD_SPEEDS[speed]);
                        printf("display clock %.2f MHz\n", hz / 1e6);
                        fps_t = time_us_64();
                        fps_n = 0;
                        speed_dirty = true;
                        speed_t = fps_t;
                    }
                    tone(BTN[i].pin == PIN_BTN_UP ? 1319 : 880, 60);
                }
                if (d) {
                    combo = 1;
                    combo_used = true;
                }
                down[i] = d;
                continue;
            }
            if (d && !down[i]) {
                tone(BTN[i].note, 120);
                printf("button %s\n", BTN[i].name);
            }
            down[i] = d;
            seen[i] |= d;
        }
        if (home && combo_used)
            combo = 1;
        tone_poll();
        uint64_t now = time_us_64();
        if (!home) {
            home_t = now;
            combo_used = false;
        } else if (!combo_used && now - home_t > 1000000) {
            patterns();
            home_t = time_us_64();
        }
        if (speed_dirty && now - speed_t >= 2000000) {
            settings.lcd_10khz = (uint16_t)(LCD_SPEEDS[speed] / 10000);
            printf("display clock saved: %s\n", settings_store() ? "ok" : "FLASH ERROR");
            speed_dirty = false;
        }
        if (now - fps_t >= 1000000) {
            lcd_fps = fps_n * 1e6f / (float)(now - fps_t);
            fps_t = now;
            fps_n = 0;
        }
        float v = battery_volts();
        bool chg = battery_charging();
        if (now - stat_t > 2000000) {
            stat_t = now;
            printf("battery %.2f V %d%% %s\n", (double)v, battery_percent(v), chg ? "charging" : "");
        }
        draw(down, seen, v, chg, combo);
        show();
        fps_n++;
    }
}
