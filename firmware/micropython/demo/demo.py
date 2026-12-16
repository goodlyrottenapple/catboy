"""
Non-interactive mockup of a Game Boy-style RPG on the handheld's screen: a
hooded cat walks out of its house into the tall grass, a wild MOSSLET appears
and the silkscreen cat (CATTO) battles it.  Original art (make_assets.py), in
GB-style 4 shades at 2x: a 268 x 168 GB-pixel widescreen view.

  uvx mpremote cp firmware/micropython/boardtest.py : + mkdir :assets
  uvx mpremote cp firmware/micropython/demo/demo.py : + cp -r firmware/micropython/demo/assets :
  uvx mpremote exec "import demo; demo.run()"

Needs boardtest.py (the LCD driver).  Runs the panel's SPI at 12 MHz (tested
clean on the first board; 24 MHz fails), ~30 fps.
"""
import json
import time

import framebuf
import micropython
from boardtest import LCD, PH, STRIDE

SW, SH = 536, 336                 # landscape screen px
FRAME_MS = 33

lcd = None
SPR = {}
glyphs = {}


# ------------------------------------------------------------------ fast copies
@micropython.viper
def _copy_map(dst: ptr8, src: ptr8, stride: int, col: int, row: int):
    bo = col >> 3
    sh = col & 7
    rsh = 8 - sh
    for r in range(536):
        s = (row + r) * stride + bo
        d = 2 + 44 * r
        for i in range(42):
            dst[d + i] = ((src[s + i] << sh) | (src[s + i + 1] >> rsh)) & 0xFF


@micropython.viper
def _invert(dst: ptr8):
    for r in range(536):
        d = 2 + 44 * r
        for i in range(42):
            dst[d + i] = dst[d + i] ^ 0xFF


# ------------------------------------------------------------------ drawing (landscape coordinates)
class Sprite:
    def __init__(self, name, w, h):
        data = open("assets/spr_%s.bin" % name, "rb").read()
        n = len(data) // 2
        self.w, self.h = w, h
        self.mask = framebuf.FrameBuffer(bytearray(data[:n]), h, w, framebuf.MONO_HLSB)
        self.ink = framebuf.FrameBuffer(bytearray(data[n:]), h, w, framebuf.MONO_HLSB)

    def draw(self, fb, x, y):
        col = SH - y - self.h
        fb.blit(self.mask, col, x, 0)      # white where opaque
        fb.blit(self.ink, col, x, 1)       # then the black ink


def rect(fb, x, y, w, h, c):
    fb.fill_rect(SH - y - h, x, h, w, c)


def glyph(ch):
    g = glyphs.get(ch)
    if g is None:
        tmp = framebuf.FrameBuffer(bytearray(8), 8, 8, framebuf.MONO_HLSB)
        tmp.text(ch, 0, 0, 1)
        g = framebuf.FrameBuffer(bytearray(32), 16, 16, framebuf.MONO_HLSB)
        g.fill(1)
        for ty in range(8):
            for tx in range(8):
                if tmp.pixel(tx, ty):
                    g.fill_rect(14 - 2 * ty, 2 * tx, 2, 2, 0)
        glyphs[ch] = g
    return g


def text(fb, s, x, y):
    for i, ch in enumerate(s):
        if ch != " ":
            fb.blit(glyph(ch), SH - y - 16, x + 16 * i, 1)


# ------------------------------------------------------------------ frame pacing
_t = 0


def frame():
    global _t
    lcd.show()
    now = time.ticks_ms()
    wait = FRAME_MS - time.ticks_diff(now, _t)
    if wait > 0:
        time.sleep_ms(wait)
    _t = time.ticks_ms()


def hold(ms):
    time.sleep_ms(ms)


# ------------------------------------------------------------------ overworld
class World:
    def __init__(self):
        w, h, stride = SIZES["map"]
        self.stride, self.mh = stride, h
        self.buf = bytearray(open("assets/map.bin", "rb").read())
        self.px, self.py = 12 * 16, 8 * 16             # GB px
        self.dir, self.pose = "d", "stand"
        self.bubble = False

    def in_grass(self):
        tx, ty = (self.px + 8) // 16, (self.py + 8) // 16
        return 19 <= tx <= 25 and 10 <= ty <= 16

    def draw(self):
        cx, cy = self.px + 8 - 134, self.py + 8 - 84   # camera, GB px (player centred)
        _copy_map(lcd.buf, self.buf, self.stride, self.mh - SH - 2 * cy, 2 * cx)
        x, y = 2 * (self.px - cx), 2 * (self.py - cy)
        SPR["%s_%s" % (self.dir, self.pose)].draw(lcd.fb, x, y)
        if self.in_grass():
            SPR["grass"].draw(lcd.fb, x, y)
        if self.bubble:
            SPR["bubble"].draw(lcd.fb, x, y - 34)

    def face(self, d):
        self.dir, self.pose = d, "stand"
        self.draw()
        frame()

    def walk(self, d, tiles):
        dx, dy = {"u": (0, -2), "d": (0, 2), "l": (-2, 0), "r": (2, 0)}[d]
        self.dir = d
        for t in range(tiles):
            step = ("stepL", "stepR")[t & 1] if d in "ud" else "step"
            for f in range(8):
                self.px += dx
                self.py += dy
                self.pose = step if f < 4 else "stand"
                self.draw()
                frame()
        self.pose = "stand"
        self.draw()
        frame()


# ------------------------------------------------------------------ transitions
def flash(n=3):
    for _ in range(n):
        _invert(lcd.buf); lcd.show(); hold(70)
        _invert(lcd.buf); lcd.show(); hold(70)


def bars_close():
    for k in range(1, 11):
        rect(lcd.fb, 0, 0, SW, k * 17, 0)
        rect(lcd.fb, 0, SH - k * 17, SW, k * 17, 0)
        frame()


# ------------------------------------------------------------------ battle
ENEMY_XY, CAT_XY = (372, 20), (40, 96)
TEXT_L1, TEXT_L2 = (24, 268), (24, 300)


class Battle:
    def __init__(self):
        self.bg = bytearray(lcd.buf)                    # same line headers as the LCD's buffer
        with open("assets/battle.bin", "rb") as f:
            for r in range(PH):
                f.readinto(memoryview(self.bg)[2 + STRIDE * r: 2 + STRIDE * r + 42])
        self.ui = bytearray(self.bg)
        self.fb = framebuf.FrameBuffer(memoryview(self.ui)[2:], 336, 536, framebuf.MONO_HLSB, STRIDE * 8)
        self.enemy, self.cat = None, None               # sprite positions (None = hidden)

    def compose(self):
        lcd.buf[:] = self.ui
        if self.enemy:
            SPR["mosslet"].draw(lcd.fb, *self.enemy)
        if self.cat:
            SPR["cat"].draw(lcd.fb, *self.cat)
        frame()

    def clear_text(self):
        rect(self.fb, 8, 256, 520, 72, 1)

    def say(self, l1, l2="", wait=900):
        self.clear_text()
        for (x, y), s in ((TEXT_L1, l1), (TEXT_L2, l2)):
            for i in range(len(s)):
                text(self.fb, s[i], x + 16 * i, y)
                if s[i] != " ":
                    self.compose()
        hold(wait)

    def enemy_hp(self, frac):
        rect(self.fb, 78, 52, 198, 6, 1)
        rect(self.fb, 78, 52, int(198 * frac), 6, 0)

    def cat_hp(self, hp, max_hp=20):
        rect(self.fb, 318, 196, 190, 6, 1)
        rect(self.fb, 318, 196, 190 * hp // max_hp, 6, 0)
        rect(self.fb, 380, 208, 128, 16, 1)
        text(self.fb, "%2d/%2d" % (hp, max_hp), 400, 208)

    def menu(self, items, pos, prompt=None):
        if prompt:                                         # "What will CATTO do?" + a FIGHT/BAG/CATS/RUN box
            self.clear_text()
            text(self.fb, prompt[0], *TEXT_L1)
            text(self.fb, prompt[1], *TEXT_L2)
            rect(self.fb, 296, 248, 240, 88, 0)
            rect(self.fb, 300, 252, 232, 80, 1)
            rect(self.fb, 302, 254, 228, 76, 0)
            rect(self.fb, 304, 256, 224, 72, 1)
            cells = ((332, 268), (444, 268), (332, 300), (444, 300))
        else:                                              # move list across the text box
            self.clear_text()
            cells = ((40, 268), (280, 268), (40, 300), (280, 300))
        for (x, y), s in zip(cells, items):
            text(self.fb, s, x, y)
        x, y = cells[pos]
        for on in (1, 0, 1, 0, 1):                         # the cursor blinks, then "A" is pressed
            rect(self.fb, x - 16, y, 16, 16, 1)
            if on:
                text(self.fb, ">", x - 16, y)
            self.compose()
            hold(220)
        hold(250)

    def lunge(self, who, dx):
        x, y = getattr(self, who)
        for k in (8, 16, 24, 16, 8, 0):
            setattr(self, who, (x + dx * k // 24, y))
            self.compose()

    def blink(self, who, n=4):
        pos = getattr(self, who)
        for _ in range(n):
            setattr(self, who, None); self.compose(); hold(60)
            setattr(self, who, pos); self.compose(); hold(60)

    def drain_enemy(self, a, b):
        for i in range(13):
            self.enemy_hp(a + (b - a) * i / 12)
            self.compose()

    def drain_cat(self, a, b):
        for hp in range(a, b - 1, -1):
            self.cat_hp(hp)
            self.compose()
            hold(40)

    def play(self):
        self.ui[:] = self.bg
        self.enemy, self.cat = None, None
        for i in range(21):                                # both slide in
            t = i / 20
            self.enemy = (int(SW + (ENEMY_XY[0] - SW) * t), ENEMY_XY[1])
            self.cat = (int(-SPR["cat"].w + (CAT_XY[0] + SPR["cat"].w) * t), CAT_XY[1])
            self.compose()
        self.say("A wild MOSSLET", "appeared!", 1000)
        text(self.fb, "MOSSLET  Lv4", 32, 24)
        self.enemy_hp(1)
        self.say("Go! CATTO!", "", 500)
        text(self.fb, "CATTO   Lv5", 316, 172)
        self.cat_hp(20)
        self.compose()
        hold(400)

        main = ("FIGHT", "BAG", "CATS", "RUN")
        moves = ("SCRATCH", "PURR", "NAP", "-")
        self.menu(main, 0, ("What will", "CATTO do?"))
        self.menu(moves, 0)
        self.say("CATTO used", "SCRATCH!", 300)
        self.lunge("cat", 1 * 32)
        self.blink("enemy")
        self.drain_enemy(1, 0.45)
        hold(500)

        self.say("Wild MOSSLET", "used LEAF TOSS!", 300)
        self.lunge("enemy", -32)
        self.blink("cat")
        self.drain_cat(20, 13)
        hold(500)

        self.menu(main, 0, ("What will", "CATTO do?"))
        self.menu(moves, 0)
        self.say("CATTO used", "SCRATCH!", 300)
        self.lunge("cat", 32)
        self.blink("enemy")
        self.drain_enemy(0.45, 0)
        hold(300)
        x, y = self.enemy                                  # faint: drops away
        for k in range(1, 9):
            self.enemy = (x, y + k * 16)
            self.compose()
        self.enemy = None
        self.compose()
        self.say("Wild MOSSLET", "fainted!", 900)
        self.say("CATTO gained", "42 EXP. Points!", 1200)


# ------------------------------------------------------------------ the show
def load(existing=None):            # existing: an LCD already on (main.py's), so EXTCOMIN has one timer
    global lcd, SIZES
    if existing:
        lcd = existing
        lcd.spi.init(baudrate=12_000_000)
    else:
        lcd = LCD(baud=12_000_000)
        lcd.on()
    SIZES = json.loads(open("assets/sprites.json").read())
    for name, (w, h) in ((k, v[:2]) for k, v in SIZES.items() if k != "map"):
        SPR[name] = Sprite(name, w, h)


def run(loops=3):                   # loops=None: forever
    if lcd is None:
        load()
    world, battle = World(), Battle()
    n = 0
    while loops is None or n < loops:
        n += 1
        world.px, world.py = 12 * 16, 8 * 16
        world.face("d")
        hold(800)
        world.walk("d", 6)
        world.walk("r", 9)
        world.walk("u", 2)
        hold(300)
        world.bubble = True
        world.draw(); frame(); hold(700)
        world.bubble = False
        world.draw(); frame()
        flash()
        bars_close()
        hold(200)
        battle.play()
        bars_close()
        hold(200)
        world.face("l")
        hold(400)
        world.walk("l", 9)
        world.walk("u", 4)
        world.face("u")
        hold(800)
