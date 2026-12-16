#include "audio.h"

#include <stdbool.h>

#include "board.h"
#include "hardware/clocks.h"
#include "hardware/dma.h"
#include "hardware/gpio.h"
#include "hardware/pwm.h"
#include "pico/time.h"


#define TOP        1023                      // PWM wrap: 10-bit duty, 195 kHz at 200 MHz
#define RING_BITS  12
#define RING_N     (1u << RING_BITS)         // 4096 samples, ~125 ms
#define TARGET     1100                      // aim to be this far ahead of the DMA (~34 ms)
#define TAIL       2200                      // held level written past the end, for late frames
#define FRAME_US   16743                     // one emulated frame (70224 cycles at 4.194304 MHz)
#define FRAME_N    548                       // samples per frame (minigb_apu AUDIO_SAMPLES)

// 16-bit: a halfword write to the PWM's compare register lands in both
// channels (narrow writes are replicated); channel B (GPIO21) is unused
static uint16_t ring[RING_N] __attribute__((aligned(RING_N * 2)));
static unsigned slice, chan;   // chan: for the test tones (the stream writes both)
static int dma_ch = -1, dma_timer = -1;
static bool running;
static uint32_t wpos;                        // next sample to write
static uint16_t hold;                        // last value written
static int32_t mprev, yprev, env;            // DC blocker and envelope (env << 8)

static void pwm_level(uint32_t v) { pwm_set_chan_level(slice, chan, (uint16_t)v); }

void audio_init(void) {
    slice = pwm_gpio_to_slice_num(PIN_SPEAKER);
    chan = pwm_gpio_to_channel(PIN_SPEAKER);
    pwm_config c = pwm_get_default_config();
    pwm_config_set_wrap(&c, TOP);
    pwm_config_set_clkdiv(&c, 1.0f);
    pwm_init(slice, &c, true);
    pwm_level(0);                            // 0 = always low: Q2 off
    gpio_set_function(PIN_SPEAKER, GPIO_FUNC_PWM);

    dma_ch = dma_claim_unused_channel(true);
    dma_timer = dma_claim_unused_timer(true);
    // samples per second = FRAME_N per emulated frame
    uint32_t rate = (uint32_t)((uint64_t)FRAME_N * 1000000 / FRAME_US);
    dma_timer_set_fraction((uint)dma_timer, 1, (uint16_t)((clock_get_hz(clk_sys) + rate / 2) / rate));
}

static void start(void) {
    for (unsigned i = 0; i < RING_N; i++)
        ring[i] = 0;
    hold = 0;
    mprev = yprev = env = 0;
    dma_channel_config c = dma_channel_get_default_config((uint)dma_ch);
    channel_config_set_transfer_data_size(&c, DMA_SIZE_16);
    channel_config_set_read_increment(&c, true);
    channel_config_set_write_increment(&c, false);
    channel_config_set_ring(&c, false, RING_BITS + 1);   // wrap the read address round the ring
    channel_config_set_dreq(&c, dma_get_timer_dreq((uint)dma_timer));
    dma_channel_configure((uint)dma_ch, &c, &pwm_hw->slice[slice].cc, ring,
                          dma_encode_endless_transfer_count(), true);
    wpos = TARGET;
    running = true;
}

void audio_pause(void) {
    if (!running)
        return;
    dma_channel_abort((uint)dma_ch);
    pwm_level(0);
    running = false;
}

static uint32_t read_pos(void) {
    return ((uint32_t)dma_hw->ch[dma_ch].read_addr - (uint32_t)ring) / 2 & (RING_N - 1);
}

void audio_frame(const int16_t *st, unsigned n, int volume) {
    if (!running)
        start();
    uint32_t r = read_pos(), fill = (wpos - r) & (RING_N - 1);
    if (fill < 64 || fill > TARGET + 2 * FRAME_N) {  // ran dry (or far ahead): back to the target
        wpos = (r + TARGET) & (RING_N - 1);
        fill = TARGET;
    }
    // The DMA's rate (a whole clock divider) and the frames' never match
    // exactly, so the fill drifts a few samples a second: keep it near the
    // target by dropping or repeating one sample in a frame (inaudible).
    int trim = fill > TARGET + 128 ? -1 : fill < TARGET - 128 ? 1 : 0;
    // gain (Q16) per volume step: 10 = 1/128 of the signal per duty step,
    // each step down ~3 dB (x 0.707); 0 = off
    static const uint16_t GAIN[AUDIO_VOL_MAX + 1] = {0, 23, 32, 45, 64, 91, 128, 181, 256, 362, 512};
    if (volume < 0)
        volume = 0;
    if (volume > AUDIO_VOL_MAX)
        volume = AUDIO_VOL_MAX;
    for (unsigned i = 0; i < n; i++) {
        int32_t m = st ? (st[2 * i] + st[2 * i + 1]) / 2 : 0;
        int32_t y = m - mprev + ((yprev * 4091) >> 12);   // DC blocker, ~6 Hz
        mprev = m;
        yprev = y;
        int32_t a = (y < 0 ? -y : y) << 8;                 // envelope: ~2 ms up, ~250 ms down
        env += a > env ? (a - env) >> 6 : -(env >> 13);
        int32_t bias = env >> 8, lvl = bias + y;
        if (lvl < 0)
            lvl = 0;
        if (lvl > 2 * bias)
            lvl = 2 * bias;
        uint32_t v = ((uint32_t)lvl * GAIN[volume]) >> 16;
        if (v > TOP)
            v = TOP;
        hold = (uint16_t)v;
        if (i == n / 2 && trim < 0)                         // drop this one
            continue;
        ring[wpos] = hold;
        wpos = (wpos + 1) & (RING_N - 1);
        if (i == n / 2 && trim > 0) {                       // repeat this one
            ring[wpos] = hold;
            wpos = (wpos + 1) & (RING_N - 1);
        }
    }
    // if the next frame is late, hold the last level -- but never as far as
    // the samples still waiting to play (it used to wrap round onto them)
    fill = (wpos - read_pos()) & (RING_N - 1);
    int tail = (int)RING_N - (int)fill - 256;
    if (tail > TAIL)
        tail = TAIL;
    for (int i = 0; i < tail; i++)
        ring[(wpos + (uint32_t)i) & (RING_N - 1)] = hold;
}

// ------------------------------------------------------------------ test
// a square wave at f Hz, duty/100 on, for ms milliseconds (pauses the stream)
static void tone(unsigned f, unsigned duty, unsigned ms) {
    const unsigned wrap = 9999;
    pwm_set_clkdiv(slice, (float)clock_get_hz(clk_sys) / ((float)f * (wrap + 1)));
    pwm_set_wrap(slice, wrap);
    pwm_level((wrap + 1) * duty / 100);
    sleep_ms(ms);
    pwm_level(0);
}

void audio_test(void) {
    static const unsigned notes[] = {523, 659, 784, 1047};   // C5 E5 G5 C6
    audio_pause();
    for (unsigned i = 0; i < sizeof notes / sizeof notes[0]; i++)
        tone(notes[i], 25, 140);
    pwm_set_clkdiv(slice, 1.0f);                       // back to the audio carrier
    pwm_set_wrap(slice, TOP);
}

// ------------------------------------------------------------------ synth
// a few square-wave voices with an exponential decay, for the boot chime
#define VOICES 6
static struct {
    uint32_t phase, inc;                     // Q16 phase per sample
    int32_t amp;                             // current amplitude (int16 range)
    int32_t decay;                           // per-sample multiplier, Q16
    int32_t delay, len;                      // samples to wait, then to play
} voice[VOICES];

void audio_note(unsigned freq, int amp, unsigned delay_ms, unsigned len_ms, unsigned decay_ms) {
    for (int i = 0; i < VOICES; i++) {
        if (voice[i].len > 0)
            continue;
        uint32_t rate = (uint32_t)((uint64_t)FRAME_N * 1000000 / FRAME_US);
        voice[i].phase = 0;
        voice[i].inc = (uint32_t)(((uint64_t)freq << 16) / rate);
        voice[i].amp = amp;
        // amplitude halves every decay_ms: 2^(-1 / (decay_ms * rate / 1000)) in Q16
        float k = decay_ms ? 1.0f - 0.6931f * 1000.0f / ((float)decay_ms * (float)rate) : 1.0f;
        voice[i].decay = (int32_t)(k * 65536.0f);
        voice[i].delay = (int32_t)(delay_ms * rate / 1000);
        voice[i].len = (int32_t)(len_ms * rate / 1000);
        return;
    }
}

void audio_synth_frame(int volume) {
    static int16_t buf[2 * FRAME_N];
    for (unsigned n = 0; n < FRAME_N; n++) {
        int32_t sum = 0;
        for (int i = 0; i < VOICES; i++) {
            if (voice[i].len <= 0)
                continue;
            if (voice[i].delay > 0) {
                voice[i].delay--;
                continue;
            }
            sum += (voice[i].phase & 0x8000) ? voice[i].amp : -voice[i].amp;
            voice[i].phase += voice[i].inc;
            voice[i].amp = (int32_t)(((int64_t)voice[i].amp * voice[i].decay) >> 16);
            voice[i].len--;
        }
        if (sum > 32767)
            sum = 32767;
        if (sum < -32768)
            sum = -32768;
        buf[2 * n] = buf[2 * n + 1] = (int16_t)sum;
    }
    audio_frame(buf, FRAME_N, volume);
}

