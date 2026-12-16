// Host test harness: runs a ROM in Peanut-GB with the firmware's widescreen
// code, driven by a script, and writes PNG screenshots of the widened frame.
//
//   cc -O2 -I src -I $PEANUT_GB_PATH tools/host/harness.c src/widescreen.c -o build/harness
//   build/harness rom.gb script.txt outdir
//
// Script, one command per line ('#' comments):
//   wait N            run N frames, no buttons
//   press BTN [N]     hold BTN for N frames (default 3), then 6 frames released
//   hold BTN N        hold BTN for N frames
//   mash BTN N        press BTN N times, 20 frames apart
//   shot NAME         write NAME.png (230 x 144 at 3x; the original 160 columns framed;
//                     zoomed like the panel while ws_letterbox is on)
//   save FILE / load FILE   emulator state + cart RAM
//   sram FILE         load a cart RAM image (a battery save)
// BTN: A B START SELECT UP DOWN LEFT RIGHT
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define ENABLE_SOUND 0
#define ENABLE_LCD 1
#include "peanut_gb.h"
#include "widescreen.h"

static uint8_t *rom;
static size_t rom_size;
static uint8_t cart_ram[0x8000];
static uint8_t frame[144][WS_W];
static bool last_zoom;                  // ws_letterbox: shots zoomed like the panel
static const char *outdir;

static uint8_t rom_read(struct gb_s *g, const uint_fast32_t a) { (void)g; return a < rom_size ? rom[a] : 0xFF; }
static uint8_t ram_read(struct gb_s *g, const uint_fast32_t a) { (void)g; return cart_ram[a & 0x7FFF]; }
static void ram_write(struct gb_s *g, const uint_fast32_t a, const uint8_t v) { (void)g; cart_ram[a & 0x7FFF] = v; }
static void err(struct gb_s *g, const enum gb_error_e e, const uint16_t a) { (void)g; fprintf(stderr, "gb error %d at %04x\n", e, a); exit(1); }
static void draw(struct gb_s *g, const uint8_t *px, const uint_fast8_t ly) {
    for (int x = 0; x < 160; x++)
        frame[ly][WS_EXT + x] = px[x] & 3;
    ws_line(g, ly, &frame[ly][WS_EXT]);
}

// ------------------------------------------------------------------ minimal PNG (stored deflate)
static uint32_t crc_table[256];
static uint32_t crc(uint32_t c, const uint8_t *b, size_t n) {
    if (!crc_table[1])
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t k = i;
            for (int j = 0; j < 8; j++) k = k & 1 ? 0xEDB88320u ^ (k >> 1) : k >> 1;
            crc_table[i] = k;
        }
    c = ~c;
    while (n--) c = crc_table[(c ^ *b++) & 0xFF] ^ (c >> 8);
    return ~c;
}
static void be32(uint8_t *p, uint32_t v) { p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
static void chunk(FILE *f, const char *type, const uint8_t *d, uint32_t n) {
    uint8_t h[8];
    be32(h, n);
    memcpy(h + 4, type, 4);
    fwrite(h, 1, 8, f);
    fwrite(d, 1, n, f);
    uint32_t c = crc(crc(0, (const uint8_t *)type, 4), d, n);
    be32(h, c);
    fwrite(h, 1, 4, f);
}
static void write_png(const char *path, const uint8_t *gray, int w, int h) {
    size_t raw_n = (size_t)(w + 1) * h, nblk = (raw_n + 65534) / 65535;
    uint8_t *raw = malloc(raw_n), *z = malloc(raw_n + nblk * 5 + 6);
    for (int y = 0; y < h; y++) {
        raw[y * (w + 1)] = 0;
        memcpy(raw + y * (w + 1) + 1, gray + y * w, w);
    }
    size_t o = 0;
    z[o++] = 0x78; z[o++] = 0x01;
    uint32_t a = 1, b = 0;
    for (size_t i = 0; i < raw_n; i++) { a = (a + raw[i]) % 65521; b = (b + a) % 65521; }
    for (size_t i = 0; i < raw_n; i += 65535) {
        size_t n = raw_n - i < 65535 ? raw_n - i : 65535;
        z[o++] = i + n == raw_n;
        z[o++] = n & 0xFF; z[o++] = n >> 8; z[o++] = ~n & 0xFF; z[o++] = (~n >> 8) & 0xFF;
        memcpy(z + o, raw + i, n);
        o += n;
    }
    be32(z + o, b << 16 | a);
    o += 4;
    FILE *f = fopen(path, "wb");
    fwrite("\x89PNG\r\n\x1a\n", 1, 8, f);
    uint8_t ihdr[13];
    be32(ihdr, w); be32(ihdr + 4, h);
    ihdr[8] = 8; ihdr[9] = 0; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
    chunk(f, "IHDR", ihdr, 13);
    chunk(f, "IDAT", z, (uint32_t)o);
    chunk(f, "IEND", NULL, 0);
    fclose(f);
    free(raw); free(z);
}

static struct gb_s gb;
static void shot(const char *name, bool wide) {
    enum { S = 3 };
    static const uint8_t GREY[4] = {232, 160, 88, 16};
    int w = WS_W * S, h = 144 * S;
    uint8_t *img = malloc((size_t)w * h);
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            int gx = x / S, gy = y / S;
            if (last_zoom) {                     // letterbox zoom, as the panel shows it
                gx = WS_EXT + x * 160 / w;
                gy = WS_LB_ROW0 + y * 160 / w;
            }
            uint8_t v = GREY[frame[gy][gx] & 3];
            if (!last_zoom && (x == WS_EXT * S - 1 || x == (WS_EXT + 160) * S) && (y / 6) % 2)   // dashed frame
                v = 255;
            img[y * w + x] = v;
        }
    char path[512];
    snprintf(path, sizeof path, "%s/%s.png", outdir, name);
    write_png(path, img, w, h);
    free(img);
    extern int ws_dbg_match, ws_dbg_total;
    extern int ws_dbg_transition, ws_dbg_battle, ws_dbg_bgp;
    printf("shot %s (%s) match %d/%d tr %d battle %d bgp %02x scx %d scy %d lcdc %02x\n", path, wide ? "wide" : "sides white", ws_dbg_match, ws_dbg_total, ws_dbg_transition, ws_dbg_battle, ws_dbg_bgp,
           gb.hram_io[0x43], gb.hram_io[0x42], gb.hram_io[0x40]);
}

static int button(const char *s) {
    static const char *N[8] = {"A", "B", "SELECT", "START", "RIGHT", "LEFT", "UP", "DOWN"};
    for (int i = 0; i < 8; i++)
        if (!strcmp(s, N[i]))
            return 1 << i;
    fprintf(stderr, "unknown button %s\n", s);
    exit(1);
}

static bool last_wide;

static void run(int frames, uint8_t pad) {
    while (frames-- > 0) {
        gb.direct.joypad = (uint8_t)~pad;
        gb_run_frame(&gb);
        ws_tick(&gb);
        last_wide = ws_fill(&gb, rom, rom_size, frame, true);
        last_zoom = ws_letterbox((const uint8_t (*)[WS_W])frame, true);
    }
}

int main(int argc, char **argv) {
    if (argc != 4) {
        fprintf(stderr, "usage: harness rom.gb script.txt outdir\n");
        return 1;
    }
    FILE *f = fopen(argv[1], "rb");
    if (!f) { perror(argv[1]); return 1; }
    fseek(f, 0, SEEK_END);
    rom_size = (size_t)ftell(f);
    rewind(f);
    rom = malloc(rom_size);
    fread(rom, 1, rom_size, f);
    fclose(f);
    outdir = argv[3];
    memset(cart_ram, 0xFF, sizeof cart_ram);
    if (gb_init(&gb, rom_read, ram_read, ram_write, err, NULL) != GB_INIT_NO_ERROR) {
        fprintf(stderr, "gb_init failed\n");
        return 1;
    }
    gb_init_lcd(&gb, draw);
    printf("widescreen support: %s\n", ws_supported(rom, rom_size) ? "yes" : "no");

    FILE *sc = fopen(argv[2], "r");
    if (!sc) { perror(argv[2]); return 1; }
    char line[256];
    while (fgets(line, sizeof line, sc)) {
        char cmd[32] = "", a1[200] = "";
        int n = -1;
        if (line[0] == '#' || sscanf(line, "%31s %199s %d", cmd, a1, &n) < 1)
            continue;
        if (!strcmp(cmd, "wait"))
            run(atoi(a1), 0);
        else if (!strcmp(cmd, "press")) {
            run(n > 0 ? n : 3, (uint8_t)button(a1));
            run(6, 0);
        } else if (!strcmp(cmd, "hold"))
            run(n, (uint8_t)button(a1));
        else if (!strcmp(cmd, "mash"))
            for (int i = 0; i < n; i++) { run(3, (uint8_t)button(a1)); run(17, 0); }
        else if (!strcmp(cmd, "log")) {          // log N BTN: hold BTN N frames, print the map check each frame
            extern int ws_dbg_match, ws_dbg_total;
            for (int i = 0; i < atoi(a1); i++) {
                run(1, n >= 0 ? 0 : 0);
                printf("%d ", ws_dbg_match);
            }
            printf("\n");
        } else if (!strcmp(cmd, "logh")) {       // logh BTN N
            extern int ws_dbg_match, ws_dbg_total;
            for (int i = 0; i < n; i++) {
                run(1, (uint8_t)button(a1));
                printf("%d ", ws_dbg_match);
            }
            printf("\n");
        }
        else if (!strcmp(cmd, "sram")) {          // sram FILE: cart RAM image (before the game reads it)
            FILE *i = fopen(a1, "rb");
            if (!i) { perror(a1); return 1; }
            fread(cart_ram, 1, sizeof cart_ram, i);
            fclose(i);
        }
        else if (!strcmp(cmd, "shot"))
            shot(a1, last_wide);
        else if (!strcmp(cmd, "save")) {
            FILE *o = fopen(a1, "wb");
            fwrite(&gb, sizeof gb, 1, o);
            fwrite(cart_ram, sizeof cart_ram, 1, o);
            fclose(o);
        } else if (!strcmp(cmd, "load")) {
            struct gb_s fresh = gb;              // keep this process's function pointers
            FILE *i = fopen(a1, "rb");
            if (!i) { perror(a1); return 1; }
            fread(&gb, sizeof gb, 1, i);
            fread(cart_ram, sizeof cart_ram, 1, i);
            fclose(i);
            gb.gb_rom_read = fresh.gb_rom_read;
            gb.gb_cart_ram_read = fresh.gb_cart_ram_read;
            gb.gb_cart_ram_write = fresh.gb_cart_ram_write;
            gb.gb_error = fresh.gb_error;
            gb.gb_serial_tx = fresh.gb_serial_tx;
            gb.gb_serial_rx = fresh.gb_serial_rx;
            gb.gb_bootrom_read = fresh.gb_bootrom_read;
            gb.display.lcd_draw_line = fresh.display.lcd_draw_line;
            gb.direct.priv = fresh.direct.priv;
        } else {
            fprintf(stderr, "unknown command %s\n", cmd);
            return 1;
        }
    }
    return 0;
}
