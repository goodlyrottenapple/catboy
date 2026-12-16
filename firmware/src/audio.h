// Speaker: GPIO20 PWM drives Q2, which switches the 8 ohm speaker (in series
// with 2 x 10 ohm) from VSYS; a Schottky catches the flyback.
//
// Sound is PWM at a ~195 kHz carrier (10-bit duty), its duty stepped by DMA
// from a ring of samples at the emulator's sample rate (one APU frame per
// emulated frame).  Q2 can only pull the speaker one way, so the signal rides
// on a bias that follows its loudness: no current in silence, and the bias
// changes too slowly to click.
#pragma once
#include <stdint.h>

#define AUDIO_VOL_MAX 10                     // volume 0 (off) .. 10, ~3 dB a step

void audio_init(void);
// queue one emulated frame of interleaved stereo samples (n per channel);
// NULL = silence (the output then settles to off)
void audio_frame(const int16_t *stereo, unsigned n, int volume);
// stop output (menu open): speaker off until the next audio_frame
void audio_pause(void);
// a little synth for the boot chime: a square-wave note of freq Hz starting
// after delay_ms, lasting len_ms, its amplitude (int16 range) halving every
// decay_ms (0 = no decay); audio_synth_frame renders and queues one frame
void audio_note(unsigned freq, int amp, unsigned delay_ms, unsigned len_ms, unsigned decay_ms);
void audio_synth_frame(int volume);
// test: a short rising arpeggio of square tones (blocking, ~0.6 s)
void audio_test(void);
