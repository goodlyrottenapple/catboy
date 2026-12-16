#include "storage.h"

#include <string.h>

#include "hardware/flash.h"
#include "pico/flash.h"
#include "pico/platform.h"
#include "pico/time.h"

#define SETTINGS_MAGIC 0x53424d47u   // "GMBS"
#define SAVE_MAGIC     0x56424d47u   // "GMBV"
#define SECTOR         FLASH_SECTOR_SIZE

typedef struct {
    uint32_t magic;
    char title[16];
    uint16_t global_checksum;        // ROM header 0x14E..0x14F
    uint16_t reserved;
    uint32_t size;
} save_hdr_t;

settings_t settings;
// version 2: volume 0..10 (version 1 had Off / Low / Med / High = 0..3)
static const settings_t DEFAULTS = {SETTINGS_MAGIC, 2, 1, 1, 0, 1, 8, 0};   // Classic greys, battery on, 1x, widescreen on, volume 8

static uint8_t sector_buf[SECTOR];   // header / settings sector being written
static save_hdr_t want_hdr;
static uint8_t *ram;
static size_t ram_size;
static uint64_t sector_t[SAVE_MAX / SECTOR];   // when each save sector was last written

static const void *flash_ptr(uint32_t off) { return (const void *)(XIP_BASE + off); }

typedef struct { uint32_t off; const uint8_t *data; } prog_t;

static void erase_program(void *p) {
    const prog_t *a = p;
    flash_range_erase(a->off, SECTOR);
    flash_range_program(a->off, a->data, SECTOR);
}

// 1 written, 0 unchanged, -1 error
static int write_sector(uint32_t off, const uint8_t *data) {
    if (memcmp(flash_ptr(off), data, SECTOR) == 0)
        return 0;
    prog_t a = {off, data};
    return flash_safe_execute(erase_program, &a, 2000) == PICO_OK ? 1 : -1;
}

void settings_load(void) {
    const settings_t *s = flash_ptr(FLASH_SETTINGS);
    settings = DEFAULTS;
    if (s->magic == SETTINGS_MAGIC && (s->version == 1 || s->version == 2)) {
        settings.grey_style = s->grey_style;
        settings.show_battery = s->show_battery ? 1 : 0;
        settings.speed = s->speed;
        if (s->wide <= 1)                        // 0xFF (erased) in settings stored before it existed
            settings.wide = s->wide;
        static const uint8_t V1[4] = {0, 4, 8, 10};   // version 1's Off / Low / Med / High
        if (s->version == 1 && s->volume <= 3)        // (0xFF: stored before volume existed)
            settings.volume = V1[s->volume];
        else if (s->version == 2 && s->volume <= 10)
            settings.volume = s->volume;
        if (s->lcd_10khz >= 100 && s->lcd_10khz <= 2500)   // 1 .. 25 MHz (0 / 0xFFFF: not set)
            settings.lcd_10khz = s->lcd_10khz;
    }
}

uint32_t settings_lcd_hz(uint32_t fallback) {
    return settings.lcd_10khz ? settings.lcd_10khz * 10000u : fallback;
}

bool settings_store(void) {
    memset(sector_buf, 0xFF, SECTOR);
    memcpy(sector_buf, &settings, sizeof settings);
    return write_sector(FLASH_SETTINGS, sector_buf) >= 0;
}


void save_attach(const uint8_t *rom, uint8_t *cart_ram, size_t size) {
    ram = cart_ram;
    ram_size = size > SAVE_MAX ? SAVE_MAX : size;
    memset(&want_hdr, 0, sizeof want_hdr);
    want_hdr.magic = SAVE_MAGIC;
    memcpy(want_hdr.title, rom + 0x134, 16);
    want_hdr.global_checksum = (uint16_t)(rom[0x14E] << 8 | rom[0x14F]);
    want_hdr.size = (uint32_t)ram_size;

    const save_hdr_t *h = flash_ptr(FLASH_SAVE_HDR);
    if (ram_size && memcmp(h, &want_hdr, sizeof want_hdr) == 0)
        memcpy(ram, flash_ptr(FLASH_SAVE_DATA), ram_size);
    else
        memset(ram, 0xFF, ram_size);
}

int save_store(uint64_t min_age_us, bool *deferred) {
    if (deferred)
        *deferred = false;
    if (!ram_size)
        return 0;
    int n = 0;
    for (size_t off = 0; off < ram_size; off += SECTOR) {
        uint64_t now = time_us_64(), *t = &sector_t[off / SECTOR];
        if (min_age_us && *t && now - *t < min_age_us &&
            memcmp(flash_ptr(FLASH_SAVE_DATA + off), ram + off, SECTOR) != 0) {
            if (deferred)
                *deferred = true;
            continue;
        }
        // cart RAM is a 32 KiB array, so a short last chunk can be written whole
        int r = write_sector(FLASH_SAVE_DATA + off, ram + off);
        if (r < 0)
            return -1;
        if (r)
            *t = now;
        n += r;
    }
    // header last: data from another ROM is only claimed once it is overwritten
    memset(sector_buf, 0xFF, SECTOR);
    memcpy(sector_buf, &want_hdr, sizeof want_hdr);
    int r = write_sector(FLASH_SAVE_HDR, sector_buf);
    return r < 0 ? -1 : n + r;
}
