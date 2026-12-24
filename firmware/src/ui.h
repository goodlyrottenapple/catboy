// Menu (drawn into a Game Boy frame, so it is scaled and dithered like the
// game) and the status side bar (battery, save notice) at screen resolution.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#include "widescreen.h"

#define GB_W 160
#define GB_H 144

#define SPEEDS 3                             // 1x, 2x, Max
extern const uint8_t SPEED_FRAMES[SPEEDS];   // game frames per screen frame
#define GREY_STYLES 4
extern const char *const GREY_NAMES[GREY_STYLES];
// black dots out of 16 (4x4 ordered dither) for GB shades 0..3
extern const uint8_t GREY_LEVELS[GREY_STYLES][4];

typedef enum { MENU_NONE, MENU_CLOSE, MENU_RESET, MENU_CHANGED } menu_action_t;

void menu_open(void);
menu_action_t menu_input(uint8_t pressed);   // JOYPAD_* bits newly pressed
void menu_status(const char *msg);           // shown in the menu's title row
void menu_draw(uint8_t frame[GB_H][WS_W], float volts);   // in the middle 160 columns

// power-on animation ("CAT BOY" wordmark): draws animation frame `frame`
// (from 0) into a widened GB frame; false once it's over
bool boot_logo_frame(uint8_t frame[GB_H][WS_W], int frame_no);
// its sound cues: the letter (0..) starting to pop at this frame, else -1;
// and the frame the shine starts
int boot_logo_pop(int frame_no);
bool boot_logo_shine(int frame_no);

#ifdef CATBOY_WELCOME
// The welcome screen takes over the full panel before core 1 starts.
typedef enum { WELCOME_WAIT, WELCOME_CHRISTMAS, WELCOME_GAME } welcome_action_t;
typedef struct {
    bool available, game;
    uint8_t last;
} welcome_t;

welcome_t welcome_open(bool available);
welcome_action_t welcome_input(welcome_t *menu, uint8_t held);
void welcome_draw(uint8_t *buf, const welcome_t *menu, const char *title);
#endif

typedef struct {
    bool battery;
    int percent;
    bool charging;
    const char *msg;                         // e.g. "SAVE ERR", or NULL
} side_t;
// region buffer of panel lines first..first+n-1 (landscape x), full height;
// mask (same layout) gets 1 where the canvas should cover the game
void side_draw(uint8_t *buf, uint8_t *mask, int first, int n, const side_t *s);
