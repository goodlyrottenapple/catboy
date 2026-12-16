// Flash layout (2 MiB):
//   0x000000  firmware (must end below FLASH_SAVE_HDR)
//   0x0EE000  save header: which ROM the save belongs to
//   0x0EF000  settings
//   0x0F0000  cartridge RAM (up to 32 KiB)
//   0x100000  ROM (up to 1 MiB)
//
// Saves are written 4 KiB sector by sector, only where the data differs
// from what is in flash.  Core 1 must have called flash_safe_execute_core_init().
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define FLASH_SAVE_HDR   0x0EE000
#define FLASH_SETTINGS   0x0EF000
#define FLASH_SAVE_DATA  0x0F0000
#define SAVE_MAX         0x8000

typedef struct {
    uint32_t magic;
    uint8_t version;
    uint8_t grey_style;          // index into GREY_LEVELS
    uint8_t show_battery;
    uint8_t speed;               // index into SPEEDS (0 = 1x)
    uint8_t wide;                // widescreen (Pokemon Red/Blue) on
    uint8_t volume;              // 0 (off) .. AUDIO_VOL_MAX
    uint16_t lcd_10khz;          // display SPI clock in 10 kHz (set in the board test); 0 = default
} settings_t;
// the display clock to ask for: the saved one, else `fallback`
uint32_t settings_lcd_hz(uint32_t fallback);

extern settings_t settings;
void settings_load(void);
bool settings_store(void);       // writes only if changed; false on flash error

// ties the save area to this ROM; loads cart RAM from flash if the save is
// this ROM's, otherwise leaves it 0xFF
void save_attach(const uint8_t *rom, uint8_t *cart_ram, size_t size);
// write cart RAM to flash: sectors written, 0 if already up to date, -1 on error.
// min_age_us > 0 (autosave): a sector written less than that long ago is left
// for later and *deferred is set -- games that use cart RAM as scratch space
// (Pokemon decompresses sprites into bank 0) then can't wear one sector out,
// while a real save in other sectors still goes straight to flash.
int save_store(uint64_t min_age_us, bool *deferred);
