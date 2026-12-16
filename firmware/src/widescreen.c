// How Pokemon Red/Blue draw the overworld (pret/pokered, home/overworld.asm):
//
// wOverworldMap holds the current map as 32x32-pixel blocks (4x4 tiles), with
// a MAP_BORDER of 3 blocks round it filled from the connected maps.  The
// visible 20x18 tiles start at block wCurrentTileBlockMapViewPointer, plus 2
// tiles across / down when wXBlockCoord / wYBlockCoord is 1, and sit in VRAM
// at wMapViewVRAMPointer.  When a step starts, both pointers move one 16-px
// square at once; SCX/SCY then scroll 2 px a frame to catch up.  So the
// screen's top-left is that view origin plus (SCX - pointer column * 8), and
// any pixel beside the screen can be looked up block -> tile (the tileset's
// blockset in ROM) -> tile graphics (already in VRAM) -> BGP.
//
// wOverworldMap shares its RAM with the buffer Pokemon pictures are unpacked
// into, and menus and text boxes are drawn over the map (full-screen menus on
// the window layer, over an untouched map), so each frame every screen tile
// is checked: the tile of whichever layer is visible there against the one
// the map predicts.  Map and menu tiles have different numbers, so even the
// save screen's corner of map (10-17% of tiles) counts while full-screen menus
// match ~nothing; below MIN_MAP_PERCENT both sides are white.
//
// Boxes (text, menus) keep their size: in each tile row a box spans from
// the left to the right edge of the original screen (dialog), both sides are
// white, so the box's white runs across the whole screen while the map shows
// above and below.  Boxes touching one edge only float over the map.
//
// People and other map objects (engine/overworld/movement.asm,
// engine/gfx/sprite_oam.asm): the game only puts objects inside the 160 x 144
// view into OAM (CheckSpriteAvailability sets the image index to $FF for the
// rest, and only shows one coming into view once the player's step ends),
// but keeps every object's screen position in wSpriteStateData1, shifting
// them all in AdvancePlayerSprite along with hSCX/hSCY and the view
// pointers.  So after each emulated frame (ws_tick) an object's screen
// position plus the view origin of that moment gives its position on the map
// (the 8-bit wrap resolved by its map square), which stays put however late
// the frame being shown is.  The sides then draw: OAM sprites (the parts
// reaching past the edge of the original screen), and objects not in the
// OAM on screen, standing, facing the way they last faced, whole wherever
// the map shows (they can still overlap the original screen while the view
// scrolls) unless a box covers any of them.
//
// Battle transitions (engine/battle/battle_transitions.asm) run before the
// opponent's picture is unpacked over wOverworldMap, so the map stays valid
// (wIsInBattle is set before them in wild battles, after them in trainer
// battles).  Each one first loads BattleTransitionTile, solid colour 3, into
// tile $FF (otherwise the font's '9'), flashes the palette (the sides use BGP
// too) and fills the screen with tile $FF.  From that tile appearing (or the
// battle flag, whichever is first) until the closing all-black palette gives
// way to the battle screen, the sides keep showing the map, filled with tile
// $FF in every row whose edge tile has been; after that, white.  The closing
// black (BattleTransition_BlackScreen) sets BGP, OBP0 and OBP1 to $FF; the
// opening flash passes through BGP = $FF alone, so all three are checked.
#include "widescreen.h"

#include <string.h>

#define ENABLE_SOUND 0
#define ENABLE_LCD 1
#define PEANUT_GB_HEADER_ONLY
#include "peanut_gb.h"

// pokered.sym (pret/pokered, Red and Blue share the WRAM layout)
#define wOverworldMap                   0xC6E8
#define wOverworldMapEnd                0xCBFC
#define wIsInBattle                     0xD057
#define wCurMap                         0xD35E
#define wCurrentTileBlockMapViewPointer 0xD35F
#define wYBlockCoord                    0xD363
#define wXBlockCoord                    0xD364
#define wCurMapHeight                   0xD368
#define wCurMapWidth                    0xD369
#define wMapBackgroundTile              0xD3AD
#define wMapViewVRAMPointer             0xD526
#define wTilesetBank                    0xD52B
#define wTilesetBlocksPtr               0xD52C
#define wSpriteStateData1               0xC100   // 16 objects x 16 bytes, 0 = player
#define wSpriteStateData2               0xC200
#define wUpdateSpritesEnabled           0xCFCB
#define wNumSprites                     0xD4E1
#define wToggleableObjectFlags          0xD5A6
#define wToggleableObjectList           0xD5CE
#define MAX_OBJECTS                     16
#define hSCX                            0xAE     // hram_io index: the game's SCX/SCY copies
#define hSCY                            0xAF
#define MAP_BORDER                      3

// I/O registers, as indices into gb->hram_io (0xFF00 + i); Peanut-GB only
// defines these in its implementation part
#define REG_LCDC 0x40
#define REG_SCY  0x42
#define REG_SCX  0x43
#define REG_BGP  0x47
#define REG_OBP0 0x48
#define REG_OBP1 0x49
#define REG_WY   0x4A
#define REG_WX   0x4B

#define HOLD_FRAMES 2                    // frames a new on/off decision must persist
#define MIN_MAP_PERCENT 5                // save screen with YES/NO: 10%, trainer card: 0.3%

typedef struct {
    uint8_t scx, scy, lcdc, bgp, obp0, obp1, wy, wx;
    uint8_t in_battle, xblk, yblk, w, h, bg_block, bank, map;
    uint16_t view_ptr, vram_ptr, blocks_ptr;
} snap_t;

static snap_t snap;
int ws_dbg_match, ws_dbg_total;           // last check, for the host harness
int ws_dbg_transition, ws_dbg_battle, ws_dbg_bgp;
static bool shown;                       // current (debounced) decision
// palettes per line: games change them mid-frame (fades write rBGP from the
// main loop), so each side row uses its own line's, like the centre
static uint8_t line_bgp[144], line_obp0[144], line_obp1[144];
static bool fresh;                       // line 0 drawn since the last ws_fill (LCD on)
static int pending;                      // frames the opposite decision has held
static uint8_t last[144][2 * WS_EXT];     // sides of the last frame drawn from the map
// Walking into a connected map, the game loads the new map's blocks during a
// frame: the snapshot (line 0) has the old map's size and view, the block
// buffer is already the new map's, and for a frame or two after that the
// screen still partly shows the old map.  Predicting from that mix draws
// garbage blocks, so around a map change any frame that doesn't fully match
// shows the previous frame's sides (objects included) again.
static uint8_t out_last[144][2 * WS_EXT];  // the sides as last output ...
static uint8_t out_scx, out_scy;           // ... and the scroll they were drawn at
static uint8_t prev_map;
static int settle;                         // frames since a map change still to watch
#define SETTLE_FRAMES 4
enum { TR_NONE, TR_ACTIVE, TR_BLACK, TR_DONE };
static int transition;                   // battle transition state, see above
#define TRANSITION_TILE 0xFF

static uint8_t wram8(struct gb_s *gb, uint16_t a) { return gb->wram[a - 0xC000]; }
static uint16_t wram16(struct gb_s *gb, uint16_t a) { return (uint16_t)(wram8(gb, a) | wram8(gb, (uint16_t)(a + 1)) << 8); }

bool ws_supported(const uint8_t *rom, size_t rom_size) {
    if (rom_size < 0x150)
        return false;
    return memcmp(rom + 0x134, "POKEMON RED", 11) == 0 || memcmp(rom + 0x134, "POKEMON BLUE", 12) == 0;
}

// VBlank (home/vblank.asm) sets rSCX/rSCY from hSCX/hSCY, copies
// wShadowOAM to OAM, then PrepareOAMData builds the next wShadowOAM.  So the
// sprites on screen show object positions from one VBlank before the scroll:
// while the player walks (2 px every 2 frames) every NPC sits 2 px off the
// map on alternate frames.  (Building OAM before the copy instead doesn't
// fit in VBlank: the copy would land 4-13 lines into the frame.)  So, on the
// overworld, the scroll is held back a frame instead, to match the sprites:
// at line 0 SCX/SCY are set to the previous frame's values, line 0 (already
// drawn at the new scroll) is drawn again, and after the frame the game's
// own values are put back.
static uint8_t prev_scx, prev_scy;       // what the game set for the last frame
static bool have_prev, held;
static uint8_t game_scx, game_scy;       // this frame's values from the game

// screen position of an OAM entry.  The game computes OAM X/Y in 8 bits, so
// a tile hanging off the left (top) edge wraps round to 248.. (240..): read
// those as negative, which the hardware never shows but the sides do.
static void oam_xy(const uint8_t *e, int *sx, int *sy) {
    *sx = e[1] - 8;
    *sy = e[0] - 16;
    if (*sx >= 200)
        *sx -= 256;
    if (*sy >= 200)
        *sy -= 256;
}

// line 0 again at the current registers: background, window, sprites
static void redraw_line0(struct gb_s *gb, uint8_t *px) {
    uint8_t lcdc = gb->hram_io[REG_LCDC], bgp = gb->hram_io[REG_BGP];
    uint8_t scx = gb->hram_io[REG_SCX], scy = gb->hram_io[REG_SCY];
    int win_x0 = (lcdc & 0x20) && gb->hram_io[REG_WY] == 0 ? gb->hram_io[REG_WX] - 7 : 160;
    uint8_t ci[160];
    uint16_t bgmap = (lcdc & 0x08) ? 0x9C00 : 0x9800;
    for (int x = 0; x < 160; x++) {
        if (x >= win_x0) {               // window: doesn't scroll, keep what was drawn
            ci[x] = 1;                   // (opaque for sprite priority)
            continue;
        }
        int bx = (scx + x) & 255, by = scy & 255;
        uint8_t t = gb->vram[bgmap - 0x8000 + (by >> 3) * 32 + (bx >> 3)];
        int addr = (lcdc & 0x10) ? 0x8000 + t * 16 : 0x9000 + (int8_t)t * 16;
        const uint8_t *row = &gb->vram[addr - 0x8000 + (by & 7) * 2];
        int bit = 7 - (bx & 7);
        ci[x] = (uint8_t)(((row[1] >> bit) & 1) << 1 | ((row[0] >> bit) & 1));
        px[x] = (lcdc & 0x01) ? (uint8_t)((bgp >> (2 * ci[x])) & 3) : 0;
    }
    if (!(lcdc & 0x02))
        return;
    int h = (lcdc & 0x04) ? 16 : 8;
    for (int i = 39; i >= 0; i--) {      // lowest index on top
        const uint8_t *e = &gb->oam[i * 4];
        int sx, sy;
        oam_xy(e, &sx, &sy);
        if (sy > 0 || sy + h <= 0)
            continue;
        uint8_t tile = h == 16 ? e[2] & 0xFE : e[2], attr = e[3];
        int r = (attr & 0x40) ? h - 1 + sy : -sy;
        const uint8_t *row = &gb->vram[tile * 16 + r * 2];
        uint8_t pal = gb->hram_io[(attr & 0x10) ? REG_OBP1 : REG_OBP0];
        for (int c = 0; c < 8; c++) {
            int x = sx + c;
            if (x < 0 || x >= 160)
                continue;
            int bit = (attr & 0x20) ? c : 7 - c;
            int k = ((row[1] >> bit) & 1) << 1 | ((row[0] >> bit) & 1);
            if (k && !((attr & 0x80) && ci[x]))
                px[x] = (uint8_t)((pal >> (2 * k)) & 3);
        }
    }
}

static void line0(struct gb_s *gb, uint8_t *px) {
    uint8_t scx = gb->hram_io[REG_SCX], scy = gb->hram_io[REG_SCY];
    int dx = (int8_t)(scx - prev_scx), dy = (int8_t)(scy - prev_scy);
    held = false;
    if (have_prev && shown && transition == TR_NONE && !wram8(gb, wIsInBattle) &&
        (dx || dy) && dx >= -4 && dx <= 4 && dy >= -4 && dy <= 4) {
        game_scx = scx;
        game_scy = scy;
        gb->hram_io[REG_SCX] = prev_scx;
        gb->hram_io[REG_SCY] = prev_scy;
        held = true;
        redraw_line0(gb, px);
    }
    snap.scx = gb->hram_io[REG_SCX];
    snap.scy = gb->hram_io[REG_SCY];
    snap.lcdc = gb->hram_io[REG_LCDC];
    snap.bgp = gb->hram_io[REG_BGP];
    snap.obp0 = gb->hram_io[REG_OBP0];
    snap.obp1 = gb->hram_io[REG_OBP1];
    snap.wy = gb->hram_io[REG_WY];
    snap.wx = gb->hram_io[REG_WX];
    snap.in_battle = wram8(gb, wIsInBattle);
    snap.map = wram8(gb, wCurMap);
    snap.xblk = wram8(gb, wXBlockCoord);
    snap.yblk = wram8(gb, wYBlockCoord);
    snap.w = wram8(gb, wCurMapWidth);
    snap.h = wram8(gb, wCurMapHeight);
    snap.bg_block = wram8(gb, wMapBackgroundTile);
    snap.bank = wram8(gb, wTilesetBank);
    snap.view_ptr = wram16(gb, wCurrentTileBlockMapViewPointer);
    snap.vram_ptr = wram16(gb, wMapViewVRAMPointer);
    snap.blocks_ptr = wram16(gb, wTilesetBlocksPtr);
}

void ws_line(struct gb_s *gb, int ly, uint8_t *px) {
    if (ly == 0) {
        line0(gb, px);
        fresh = true;
    }
    if (ly >= 0 && ly < 144) {
        line_bgp[ly] = gb->hram_io[REG_BGP];
        line_obp0[ly] = gb->hram_io[REG_OBP0];
        line_obp1[ly] = gb->hram_io[REG_OBP1];
    }
}

typedef struct {
    struct gb_s *gb;
    const uint8_t *blockset;             // in ROM
    int stride, rows;                    // overworld map size in blocks, border included
    int ox, oy;                          // map-space pixel of the screen's top-left
} view_t;

// tile number at map-space pixel (x, y)
static uint8_t tile_at(const view_t *v, int x, int y) {
    int bx = x >> 5, by = y >> 5;        // arithmetic shift: negative -> outside
    uint8_t block = snap.bg_block;
    if (bx >= 0 && by >= 0 && bx < v->stride && by < v->rows)
        block = wram8(v->gb, (uint16_t)(wOverworldMap + by * v->stride + bx));
    return v->blockset[block * 16 + ((y >> 3) & 3) * 4 + ((x >> 3) & 3)];
}

// colour index (before BGP) of pixel (x & 7, y & 7) of BG tile t
static int tile_ci(struct gb_s *gb, uint8_t t, int x, int y) {
    int addr = (snap.lcdc & 0x10) ? 0x8000 + t * 16 : 0x9000 + (int8_t)t * 16;
    const uint8_t *row = &gb->vram[addr - 0x8000 + (y & 7) * 2];
    int bit = 7 - (x & 7);
    return ((row[1] >> bit) & 1) << 1 | ((row[0] >> bit) & 1);
}

// shade of BG tile t's pixel (x & 7, y & 7) on screen row `row`
static uint8_t tile_shade(struct gb_s *gb, uint8_t t, int x, int y, int row) {
    return (uint8_t)((line_bgp[row] >> (2 * tile_ci(gb, t, x, y))) & 3);
}

// shade of the map at map-space pixel (x, y), shown on screen row `row`
static uint8_t shade_at(const view_t *v, int x, int y, int row) {
    return tile_shade(v->gb, tile_at(v, x, y), x, y, row);
}

// tile number visible at screen pixel (sx, sy) of the original 160 x 144:
// the window's if it covers the point, else the background's
static uint8_t visible_tile(struct gb_s *gb, int sx, int sy) {
    if ((snap.lcdc & 0x20) && sy >= snap.wy && sx + 7 >= snap.wx) {
        uint16_t winmap = (snap.lcdc & 0x40) ? 0x9C00 : 0x9800;
        int wx = (sx + 7 - snap.wx) >> 3, wy = (sy - snap.wy) >> 3;
        return gb->vram[winmap - 0x8000 + (wy & 31) * 32 + (wx & 31)];
    }
    uint16_t bgmap = (snap.lcdc & 0x08) ? 0x9C00 : 0x9800;
    int bx = ((snap.scx + sx) >> 3) & 31, by = ((snap.scy + sy) >> 3) & 31;
    return gb->vram[bgmap - 0x8000 + by * 32 + bx];
}

// map-space pixel of the screen's top-left from the view pointers and scroll
static bool view_origin(uint16_t view_ptr, uint8_t xblk, uint8_t yblk, uint16_t vram_ptr,
                        uint8_t scx, uint8_t scy, int stride, int rows, int *ox, int *oy) {
    int idx = view_ptr - wOverworldMap;
    if (idx < 0 || idx >= stride * rows || vram_ptr < 0x9800 || vram_ptr >= 0x9C00)
        return false;
    int col = (vram_ptr - 0x9800) & 31, row = ((vram_ptr - 0x9800) >> 5) & 31;
    *ox = (idx % stride) * 32 + (xblk ? 16 : 0) + (int8_t)(scx - col * 8);
    *oy = (idx / stride) * 32 + (yblk ? 16 : 0) + (int8_t)(scy - row * 8);
    return true;
}

// does the map explain what's on screen?
static bool map_visible(struct gb_s *gb, const uint8_t *rom, size_t rom_size, view_t *v) {
    if ((snap.in_battle && transition != TR_ACTIVE && transition != TR_BLACK) ||
        !(snap.lcdc & 0x80) || !(snap.lcdc & 0x01))
        return false;
    v->gb = gb;
    v->stride = snap.w + 2 * MAP_BORDER;
    v->rows = snap.h + 2 * MAP_BORDER;
    if (snap.w == 0 || snap.h == 0 || wOverworldMap + v->stride * v->rows > wOverworldMapEnd)
        return false;
    if (snap.blocks_ptr < 0x4000 || snap.blocks_ptr >= 0x8000)
        return false;
    size_t bs = (size_t)snap.bank * 0x4000 + (snap.blocks_ptr - 0x4000);
    if (bs + 256 * 16 > rom_size)
        return false;
    v->blockset = rom + bs;
    if (!view_origin(snap.view_ptr, snap.xblk, snap.yblk, snap.vram_ptr, snap.scx, snap.scy,
                     v->stride, v->rows, &v->ox, &v->oy))
        return false;

    if (transition == TR_ACTIVE || transition == TR_BLACK)
        return true;                     // the transition replaces tiles: don't compare

    // compare every visible screen tile with the prediction
    int match = 0, total = 0;
    for (int sy = 4; sy < 144; sy += 8)
        for (int sx = 4; sx < 160; sx += 8) {
            total++;
            match += visible_tile(gb, sx, sy) == tile_at(v, v->ox + sx, v->oy + sy);
        }
    ws_dbg_match = match;
    ws_dbg_total = total;
    return match * 100 >= total * MIN_MAP_PERCENT;
}

static bool transition_tile_loaded(struct gb_s *gb) {
    const uint8_t *t = &gb->vram[0x8FF0 - 0x8000];  // tile $FF in either addressing mode
    for (int i = 0; i < 16; i++)
        if (t[i] != 0xFF)
            return false;
    return true;
}

// battle transition state machine, before the map check
static void track_transition(struct gb_s *gb) {
    static int frames;
    bool tile = transition_tile_loaded(gb);
    switch (transition) {
    case TR_NONE:                        // a battle starting from the map
        if (snap.in_battle || tile) {
            transition = shown ? TR_ACTIVE : TR_DONE;
            frames = 0;
        }
        break;
    case TR_ACTIVE:
        if (snap.bgp == 0xFF && snap.obp0 == 0xFF && snap.obp1 == 0xFF)
            transition = TR_BLACK;       // closing all-black palettes
        else if (++frames > 900)         // never saw it: give up
            transition = TR_DONE;
        break;
    case TR_BLACK:
        if (snap.bgp != 0xFF)
            transition = TR_DONE;        // battle screen
        break;
    case TR_DONE:
        if (!snap.in_battle && !tile)
            transition = TR_NONE;
        break;
    }
}

// ------------------------------------------------------------------ objects
typedef struct {
    uint8_t picture, facing, slot, grass;
    bool valid;                          // position known
    int mx, my;                          // map-space pixel of the top-left
} obj_t;
static obj_t objs[MAX_OBJECTS];

// 8-bit screen coordinate c + origin o, taking the wrap nearest to `near`
static int unwrap(uint8_t c, int o, int near) {
    int p = o + c;
    p += ((near - p + 128) >> 8) * 256;  // arithmetic shift: floor
    return p;
}

void ws_tick(struct gb_s *gb) {
    if (held) {                          // the game's scroll back (unless it changed it since)
        if (gb->hram_io[REG_SCX] == prev_scx && gb->hram_io[REG_SCY] == prev_scy) {
            gb->hram_io[REG_SCX] = game_scx;
            gb->hram_io[REG_SCY] = game_scy;
        }
        held = false;
    }
    prev_scx = gb->hram_io[REG_SCX];
    prev_scy = gb->hram_io[REG_SCY];
    have_prev = true;
    int stride = wram8(gb, wCurMapWidth) + 2 * MAP_BORDER, rows = wram8(gb, wCurMapHeight) + 2 * MAP_BORDER;
    int ox, oy;
    bool ok = !wram8(gb, wIsInBattle) &&
              view_origin(wram16(gb, wCurrentTileBlockMapViewPointer), wram8(gb, wXBlockCoord),
                          wram8(gb, wYBlockCoord), wram16(gb, wMapViewVRAMPointer),
                          gb->hram_io[hSCX], gb->hram_io[hSCY], stride, rows, &ox, &oy);
    for (int n = 0; n < MAX_OBJECTS; n++) {
        const uint8_t *s1 = &gb->wram[wSpriteStateData1 - 0xC000 + n * 16];
        const uint8_t *s2 = &gb->wram[wSpriteStateData2 - 0xC000 + n * 16];
        obj_t *o = &objs[n];
        o->picture = s1[0];
        o->facing = s1[9];
        o->grass = s2[7];
        o->slot = s2[0xE];
        o->valid = ok;
        if (ok) {
            // map square (x + 4, y + 4) -> map space, the border included;
            // objects stand 4 px up
            int gx = (s2[5] - 4 + 2 * MAP_BORDER) * 16, gy = (s2[4] - 4 + 2 * MAP_BORDER) * 16 - 4;
            o->mx = unwrap(s1[6], ox, gx);
            o->my = unwrap(s1[4], oy, gy);
            // the screen position only means something once the game has
            // placed the object: UpdateNPCSprite calls
            // InitializeSpriteScreenPosition only when the object is in view
            // and the player is standing still, and then it's within a step
            // of its square.  Until then it can be 0,0 with no relation to
            // it; the object stands on its square, which is exactly where
            // the game will put it, so draw it there.
            if (!(o->mx > gx - 16 && o->mx < gx + 16 && o->my > gy - 16 && o->my < gy + 16)) {
                o->mx = gx;
                o->my = gy;
            }
        }
    }
}

static bool object_toggled_off(struct gb_s *gb, int n) {
    for (int i = 0; i < 32; i++) {
        uint8_t id = wram8(gb, (uint16_t)(wToggleableObjectList + 2 * i));
        if (id == 0xFF)
            return false;
        if (id == n) {
            uint8_t f = wram8(gb, (uint16_t)(wToggleableObjectList + 2 * i + 1));
            return wram8(gb, (uint16_t)(wToggleableObjectFlags + (f >> 3))) >> (f & 7) & 1;
        }
    }
    return false;
}

// one 8 x 8 (or 8 x 16) sprite at screen (sx, sy) of the original 160 x 144.
// whole = also draw over the original screen, where it shows map.
static void draw_obj(struct gb_s *gb, const view_t *v, uint8_t frame[][WS_W], const bool *white_row,
                     int sx, int sy, uint8_t tile, uint8_t attr, int h, bool whole) {
    if (h == 16)
        tile &= 0xFE;
    for (int r = 0; r < h; r++) {
        int y = sy + r;
        if (y < 0 || y >= 144 || white_row[y >> 3])
            continue;
        int tr = (attr & 0x40) ? h - 1 - r : r;
        const uint8_t *row = &gb->vram[tile * 16 + tr * 2];
        for (int c = 0; c < 8; c++) {
            int x = sx + c;
            if (x < -WS_EXT || x >= 160 + WS_EXT)
                continue;
            bool centre = x >= 0 && x < 160;
            if (centre && (!whole || visible_tile(gb, x, y) != tile_at(v, v->ox + x, v->oy + y)))
                continue;
            int bit = (attr & 0x20) ? c : 7 - c;
            int ci = ((row[1] >> bit) & 1) << 1 | ((row[0] >> bit) & 1);
            if (!ci)
                continue;
            if ((attr & 0x80) && tile_ci(gb, tile_at(v, v->ox + x, v->oy + y), v->ox + x, v->oy + y))
                continue;                // behind the grass
            uint8_t pal = (attr & 0x10) ? line_obp1[y] : line_obp0[y];
            frame[y][WS_EXT + x] = (uint8_t)((pal >> (2 * ci)) & 3);
        }
    }
}

// is every dot of the 16 x 16 object at (sx, sy) map (not a box)?  The game
// hides an object a text box covers any of, so do the same.
static bool object_clear(struct gb_s *gb, const view_t *v, const bool *white_row, int sx, int sy) {
    for (int y = sy; y < sy + 16; y++) {
        if (y < 0 || y >= 144)
            continue;
        if (white_row[y >> 3])
            return false;
        for (int x = sx; x < sx + 16; x++)
            if (x >= 0 && x < 160 && visible_tile(gb, x, y) != tile_at(v, v->ox + x, v->oy + y))
                return false;
    }
    return true;
}

// does the OAM on screen hold a sprite of this object (tiles from its VRAM
// slot, at about its position)?
static bool in_oam(struct gb_s *gb, int base, int ntiles, int sx, int sy) {
    for (int i = 0; i < 40; i++) {
        const uint8_t *e = &gb->oam[i * 4];
        int t = e[2] & 0x7F, ex, ey;
        oam_xy(e, &ex, &ey);
        int dx = ex - sx, dy = ey - sy;
        if (ey > -16 && ey < 144 && t >= base && t < base + ntiles &&
            dx > -24 && dx < 24 && dy > -24 && dy < 24)
            return true;
    }
    return false;
}

static void draw_objects(struct gb_s *gb, const view_t *v, uint8_t frame[][WS_W], const bool *white_row) {
    if (!(snap.lcdc & 0x02) || wram8(gb, wUpdateSpritesEnabled) != 1)
        return;
    int h = (snap.lcdc & 0x04) ? 16 : 8;
    // objects the OAM on screen doesn't show: hidden for being out of view,
    // not yet shown after coming into view, or behind a text box (draw_obj
    // only draws where the map shows, and only objects no box covers any of)
    int num = wram8(gb, wNumSprites);
    for (int n = MAX_OBJECTS - 1; n >= 1; n--) {
        const obj_t *o = &objs[n];
        if (n > num || !o->valid || !o->picture || o->slot == 0 || o->slot > 0xB ||
            object_toggled_off(gb, n))
            continue;
        int sx = o->mx - v->ox, sy = o->my - v->oy;
        if (sx <= -WS_EXT - 16 || sx >= 160 + WS_EXT || sy <= -16 || sy >= 144)
            continue;
        // standing still, as PrepareOAMData would draw image index
        // (slot - 1) << 4 | facing (data/sprites/facings.asm)
        int slot = o->slot - 1;
        int base = slot == 0xB ? 0xA * 12 + 4 : slot * 12;
        if (in_oam(gb, base, slot >= 0xA ? 4 : 12, sx, sy) || !object_clear(gb, v, white_row, sx, sy))
            continue;
        static const uint8_t PAT[4] = {0x00, 0x04, 0x08, 0x08};   // down, up, left, right
        int f = (o->facing >> 2) & 3;
        uint8_t pat = slot >= 0xA ? 0 : PAT[f];
        bool flip = slot < 0xA && f == 3;
        uint8_t prio = o->grass & 0x80;
        for (int t = 0; t < 4; t++) {
            int tx = (t & 1) ^ flip ? 8 : 0, ty = (t & 2) ? 8 : 0;
            uint8_t attr = (uint8_t)((flip ? 0x20 : 0) | (t >= 2 ? prio : 0));
            draw_obj(gb, v, frame, white_row, sx + tx, sy + ty, (uint8_t)(base + pat + t), attr, 8, true);
        }
    }
    // OAM: the parts of sprites reaching past the edges (lowest index on top)
    for (int i = 39; i >= 0; i--) {
        const uint8_t *e = &gb->oam[i * 4];
        int sx, sy;
        oam_xy(e, &sx, &sy);
        if (sy <= -h || sy >= 144 || (sx >= 0 && sx + 8 <= 160))
            continue;
        draw_obj(gb, v, frame, white_row, sx, sy, e[2], e[3], h, false);
    }
}

bool ws_fill(struct gb_s *gb, const uint8_t *rom, size_t rom_size, uint8_t frame[][WS_W], bool enable) {
    view_t v;
    // LCD off (e.g. while a map loads): nothing was drawn and the registers
    // and VRAM describe no picture, so leave the frame as it is (the caller
    // keeps showing the last one)
    if (!fresh)
        return shown;
    fresh = false;
    track_transition(gb);
    ws_dbg_transition = transition;
    ws_dbg_battle = snap.in_battle;
    ws_dbg_bgp = snap.bgp;
    bool want = enable && map_visible(gb, rom, rom_size, &v);
    if (want && (transition == TR_ACTIVE || transition == TR_BLACK)) {
        shown = true;                    // no debounce during the transition
        pending = 0;
    }
    bool map_changed = wram8(gb, wCurMap) != snap.map || snap.map != prev_map;
    prev_map = snap.map;
    if (map_changed)
        settle = SETTLE_FRAMES;
    else if (settle)
        settle--;
    if (want && shown && transition == TR_NONE &&
        (map_changed || (settle && ws_dbg_match < ws_dbg_total))) {
        // moved along with the scroll since (the strip that opens at an edge
        // repeats the nearest row / column)
        int dx = (int8_t)(snap.scx - out_scx), dy = (int8_t)(snap.scy - out_scy);
        for (int y = 0; y < 144; y++) {
            int sy = y + dy < 0 ? 0 : y + dy > 143 ? 143 : y + dy;
            for (int x = 0; x < 2 * WS_EXT; x++) {
                int sx = x + dx, lo = x < WS_EXT ? 0 : WS_EXT, hi = lo + WS_EXT - 1;
                sx = sx < lo ? lo : sx > hi ? hi : sx;
                frame[y][x < WS_EXT ? x : x + 160] = out_last[sy][sx];
            }
        }
        return shown;
    }
    if (want != shown) {
        if (++pending >= HOLD_FRAMES) {
            shown = want;
            pending = 0;
        }
    } else {
        pending = 0;
    }
    if (shown && want) {
        for (int y = 0; y < 144; y++) {
            for (int x = 0; x < WS_EXT; x++)
                last[y][x] = shade_at(&v, v.ox + x - WS_EXT, v.oy + y, y);
            for (int x = 0; x < WS_EXT; x++)
                last[y][WS_EXT + x] = shade_at(&v, v.ox + 160 + x, v.oy + y, y);
        }
    } else if (!shown) {
        memset(last, 0, sizeof last);
    }                                    // shown but not predictable this frame: keep the last sides
    for (int y = 0; y < 144; y++) {
        memcpy(frame[y], last[y], WS_EXT);
        memcpy(frame[y] + WS_EXT + 160, last[y] + WS_EXT, WS_EXT);
    }
    if (shown && want && (transition == TR_ACTIVE || transition == TR_BLACK)) {
        for (int r = 0; r < 18; r++) {          // rows the transition has filled at the edge: fill the side too
            int sy = r * 8 + 4;
            bool left = visible_tile(gb, 4, sy) == TRANSITION_TILE;
            bool right = visible_tile(gb, 155, sy) == TRANSITION_TILE;
            for (int y = r * 8; y < r * 8 + 8; y++) {
                for (int x = 0; left && x < WS_EXT; x++)
                    frame[y][x] = tile_shade(gb, TRANSITION_TILE, snap.scx + x - WS_EXT, y, y);
                for (int x = 0; right && x < WS_EXT; x++)
                    frame[y][WS_EXT + 160 + x] = tile_shade(gb, TRANSITION_TILE, snap.scx + 160 + x, y, y);
            }
        }
    } else if (shown && want) {
        // rows a box spans edge to edge (text boxes): white both sides, so the
        // box reads as a band across the screen.  A box touching only one
        // edge (START menu, item list, save info) floats over the map, which
        // carries on beside it.
        bool white_row[18];
        for (int r = 0; r < 18; r++) {
            int sy = r * 8 + 4;
            bool left = visible_tile(gb, 4, sy) != tile_at(&v, v.ox + 4, v.oy + sy);
            bool right = visible_tile(gb, 155, sy) != tile_at(&v, v.ox + 155, v.oy + sy);
            white_row[r] = left && right;
            if (white_row[r])
                for (int y = r * 8; y < r * 8 + 8; y++) {
                    memset(frame[y], 0, WS_EXT);
                    memset(frame[y] + WS_EXT + 160, 0, WS_EXT);
                }
        }
        if (transition == TR_NONE)
            draw_objects(gb, &v, frame, white_row);
    }
    for (int y = 0; y < 144; y++) {
        memcpy(out_last[y], frame[y], WS_EXT);
        memcpy(out_last[y] + WS_EXT, frame[y] + WS_EXT + 160, WS_EXT);
    }
    out_scx = snap.scx;
    out_scy = snap.scy;
    return shown;
}

// ------------------------------------------------------------------ letterbox
// The intro (Game Freak logo, Gengar vs Nidorino) is drawn in a 160 x 80 band
// with 32 black rows above and below.  While it's up the panel shows rows
// WS_LB_ROW0.. scaled to the full width instead (the band plus a little of
// each bar, so the shooting star still streaks in from the edge).  On when a
// frame has exactly 32 black rows at both top and bottom for 2 frames; off
// when both bars are nearly gone for 2 frames (the closing fade, or START
// skipping to the title).  Sprites crossing the bars (the star) and all-black
// frames don't change it.
static bool row_black(const uint8_t *row) {
    for (int x = 0; x < 160; x++)
        if ((row[WS_EXT + x] & 3) != 3)
            return false;
    return true;
}

bool ws_letterbox(const uint8_t frame[][WS_W], bool enable) {
    static bool on;
    static int in, out;
    if (!enable) {
        on = false;
        in = out = 0;
        return false;
    }
    int top = 0, bot = 0;
    while (top < 144 && row_black(frame[top]))
        top++;
    if (top == 144)
        return on;                       // all black: no evidence either way
    while (bot < 144 && row_black(frame[143 - bot]))
        bot++;
    in = top == 32 && bot == 32 ? in + 1 : 0;
    out = top < 8 && bot < 8 ? out + 1 : 0;
    if (!on && in >= 2)
        on = true;
    else if (on && out >= 2)
        on = false;
    return on;
}

