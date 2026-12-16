// Christmas demo sound: Game Boy APU (minigb_apu) music + a meow sampler.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define XA_SAMPLES 548                       // per call: one 59.7 Hz frame at ~32.7 kHz
#define XA_CATS 5                            // voice 0: your cat; 1..4: the choir
#define XA_STEP_FRAMES 15                    // an eighth note: 15 frames (~119.5 BPM)

void xa_init(void);
// render one frame: XA_SAMPLES interleaved stereo int16 (for audio_frame)
void xa_frame(int16_t *stereo);
void xa_meow(int cat);                       // that cat meows a tone of the current chord
void xa_jingle(void);                        // the choir (voices 1..4) sings the Jingle Bells chorus
bool xa_jingling(void);
void xa_beat_toggle(void);
bool xa_beat_on(void);
int xa_frames_since_beat(void);              // frames since the last quarter-note beat
int xa_bar(void);                            // 0..
float xa_cat_level(int cat);                 // 0..1: how loud that cat is singing now
