// Christmas demo sound (xmas_audio.h).
//
// Music: a little tracker driving the Game Boy's sound chip, emulated by
// minigb_apu (the same engine the emulator uses), one register update per
// frame: an oom-pah bass on the wave channel, off-beat chord stabs on pulse 2,
// hats / sleigh-bell shimmer and a snare on the noise channel, and the Jingle
// Bells tune on pulse 1 when asked.  8 bars of the Jingle Bells chords, looped.
//
// Cats: CC0 meow recordings (src/xmas_meows.h, tools/mksamples.py) played by
// a 4-voice sampler, transposed to a tone of the current chord (into the
// octave nearest the recording's own pitch, so it never sounds chipmunked).
#include "xmas_audio.h"

#include <math.h>
#include <string.h>

#include "minigb_apu.h"
#include "xmas_meows.h"

static struct minigb_apu_ctx apu;
#define APU_BUF_N 1100                          // >= AUDIO_SAMPLES_TOTAL (548 x 2; not a constant expression)
static int16_t apu_buf[APU_BUF_N];
#define OUT_RATE (AUDIO_SAMPLES * 59.7275f)

// ------------------------------------------------------------------ APU helpers
static void w(uint16_t a, uint8_t v) { minigb_apu_audio_write(&apu, a, v); }

static float midi_hz(int m) { return 440.0f * powf(2.0f, (m - 69) / 12.0f); }

static void pulse(int ch, int midi, uint8_t duty, uint8_t env) {   // ch 1 or 2
    int x = 2048 - (int)lroundf(131072.0f / midi_hz(midi));
    uint16_t base = ch == 1 ? 0xFF10 : 0xFF15;
    if (ch == 1)
        w(0xFF10, 0x00);                         // no sweep
    w(base + 1, (uint8_t)(duty << 6));
    w(base + 2, env);
    w(base + 3, (uint8_t)x);
    w(base + 4, (uint8_t)(0x80 | (x >> 8)));
}

static void wave(int midi, uint8_t len) {
    int x = 2048 - (int)lroundf(65536.0f / midi_hz(midi));
    w(0xFF1A, 0x80);
    w(0xFF1B, len);                              // 256 - length, in 1/256 s
    w(0xFF1C, 0x20);                             // full level
    w(0xFF1D, (uint8_t)x);
    w(0xFF1E, (uint8_t)(0xC0 | (x >> 8)));       // trigger, length on
}

static void noise(uint8_t env, uint8_t poly) {
    w(0xFF21, env);
    w(0xFF22, poly);
    w(0xFF23, 0x80);
}

// ------------------------------------------------------------------ song
static const int CHORDS[8][3] = {               // root, third, fifth (MIDI)
    {60, 64, 67}, {60, 64, 67}, {60, 64, 67}, {60, 64, 67},
    {65, 69, 72}, {60, 64, 67}, {62, 66, 69}, {67, 71, 74},   // F C D G
};
static const struct { uint8_t note, len; } JINGLE[] = {   // public domain (1857): MIDI, eighths
    {76, 2}, {76, 2}, {76, 4},  {76, 2}, {76, 2}, {76, 4},
    {76, 2}, {79, 2}, {72, 3}, {74, 1},  {76, 8},
    {77, 2}, {77, 2}, {77, 3}, {77, 1},  {77, 2}, {76, 2}, {76, 2}, {76, 1}, {76, 1},
    {76, 2}, {74, 2}, {74, 2}, {76, 2},  {74, 4}, {79, 4},
};
#define NJINGLE (int)(sizeof JINGLE / sizeof JINGLE[0])

static int frame_n;                             // frames since the loop started
static bool beat = true;
static int jingle_i = -1, jingle_next_step;
static bool beat_before_jingle;

int xa_bar(void) { return frame_n / (8 * XA_STEP_FRAMES) % 8; }
int xa_frames_since_beat(void) { return frame_n % (2 * XA_STEP_FRAMES); }
bool xa_beat_on(void) { return beat; }
bool xa_jingling(void) { return jingle_i >= 0; }
void xa_beat_toggle(void) {
    if (!xa_jingling())
        beat = !beat;
}

// ------------------------------------------------------------------ sampler
typedef struct {
    const int8_t *d;
    uint32_t len, pos;          // pos in 16.16 sample units
    uint32_t step;
    int fade;                   // >0: fading out, samples left
    int gate;                   // frames until the fade starts (-1 = play it out)
    float level;
} voice_t;

static voice_t voices[XA_CATS];
static const struct { const int8_t *d; uint32_t len; float root; } MEOWS[XA_CATS] = {
    {SMP_MEOW, sizeof SMP_MEOW, SMP_MEOW_ROOT},          // your cat
    {SMP_CHIRP, sizeof SMP_CHIRP, SMP_CHIRP_ROOT},       // the choir
    {SMP_BEG, sizeof SMP_BEG, SMP_BEG_ROOT},
    {SMP_KITTEN, sizeof SMP_KITTEN, SMP_KITTEN_ROOT},
    {SMP_MEOW, sizeof SMP_MEOW, SMP_MEOW_ROOT},
};
#define FADE_N 600                              // ~18 ms

static void voice_start(int c, int midi, int gate_frames) {
    float hz = midi_hz(midi);
    while (hz > MEOWS[c].root * 1.41f)          // into the recording's own octave
        hz *= 0.5f;
    while (hz < MEOWS[c].root / 1.41f)
        hz *= 2.0f;
    voice_t *v = &voices[c];
    v->d = MEOWS[c].d;
    v->len = MEOWS[c].len;
    v->pos = 0;
    v->step = (uint32_t)(hz / MEOWS[c].root * SAMPLE_RATE_HZ / OUT_RATE * 65536.0f);
    v->fade = 0;
    v->gate = gate_frames;
}

static const int CAT_TONE[XA_CATS] = {0, 2, 1, 0, 2};   // which chord tone each voice takes

void xa_meow(int cat) { voice_start(cat, CHORDS[xa_bar()][CAT_TONE[cat]], -1); }

float xa_cat_level(int cat) { return voices[cat].d ? voices[cat].level : 0; }

void xa_jingle(void) {
    if (xa_jingling())
        return;
    beat_before_jingle = beat;
    beat = true;
    frame_n = 0;                                 // the tune and the chords start together
    jingle_i = 0;
    jingle_next_step = 0;
}

// ------------------------------------------------------------------ per frame
static void sequence(void) {
    if (frame_n % XA_STEP_FRAMES)
        return;
    int step = frame_n / XA_STEP_FRAMES, s = step % 8;
    const int *ch = CHORDS[xa_bar()];
    if (beat) {
        if (s % 2 == 0)                          // oom: root and fifth, alternating
            wave((s % 4 == 0 ? ch[0] : ch[2]) - 24, 154);   // ~0.4 s of each 0.5 s beat
        else                                     // pah: a short chord stab
            pulse(2, (s % 4 == 1 ? ch[1] : ch[2]) + 12, 1, 0x61);
        if (s == 2 || s == 6)
            noise(0xA2, 0x34);                   // snare
        else
            noise(s % 2 ? 0x51 : 0x31, 0x08);    // bright metallic tick: sleigh bells
    }
    if (jingle_i >= 0 && step == jingle_next_step) {
        if (jingle_i >= NJINGLE) {
            jingle_i = -1;
            beat = beat_before_jingle;
            w(0xFF12, 0x00);
            return;
        }
        int n = JINGLE[jingle_i].note, len = JINGLE[jingle_i].len;
        pulse(1, n, 2, 0x75);                     // the tune, softly, under the cats
        voice_start(1 + jingle_i % (XA_CATS - 1), n, len * XA_STEP_FRAMES * 8 / 10);   // round the choir
        jingle_next_step += len;
        jingle_i++;
    }
}

void xa_init(void) {
    minigb_apu_audio_init(&apu);
    w(0xFF26, 0x80);                             // sound on
    w(0xFF24, 0x77);                             // master volume
    w(0xFF25, 0xFF);                             // every channel to both sides
    static const uint8_t TRI[16] = {0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF,
                                    0xFE, 0xDC, 0xBA, 0x98, 0x76, 0x54, 0x32, 0x10};
    w(0xFF1A, 0x00);
    for (int i = 0; i < 16; i++)
        w((uint16_t)(0xFF30 + i), TRI[i]);
    memset(voices, 0, sizeof voices);
}

void xa_frame(int16_t *out) {
    sequence();
    minigb_apu_audio_callback(&apu, apu_buf);
    for (int c = 0; c < XA_CATS; c++) {
        voice_t *v = &voices[c];
        if (v->gate > 0 && --v->gate == 0 && !v->fade)
            v->fade = FADE_N;
    }
    float peak[XA_CATS] = {0};
    for (int i = 0; i < XA_SAMPLES; i++) {
        float m = 0;
        for (int c = 0; c < XA_CATS; c++) {
            voice_t *v = &voices[c];
            if (!v->d)
                continue;
            uint32_t k = v->pos >> 16;
            if (k + 1 >= v->len) {
                v->d = 0;
                continue;
            }
            float f = (v->pos & 0xFFFF) / 65536.0f;
            float s = v->d[k] + (v->d[k + 1] - v->d[k]) * f;
            if (v->fade) {
                s *= (float)v->fade / FADE_N;
                if (--v->fade == 0)
                    v->d = 0;
            }
            v->pos += v->step;
            m += s;
            float a = fabsf(s) / 127.0f;
            if (a > peak[c])
                peak[c] = a;
        }
        for (int ch = 0; ch < 2; ch++) {
            float x = apu_buf[2 * i + ch] * 0.55f + m * 150.0f;
            out[2 * i + ch] = (int16_t)(x > 32767 ? 32767 : x < -32768 ? -32768 : x);
        }
    }
    for (int c = 0; c < XA_CATS; c++)                       // a smoothed loudness for the faces
        voices[c].level += (peak[c] - voices[c].level) * (peak[c] > voices[c].level ? 0.7f : 0.25f);
    frame_n++;
}
