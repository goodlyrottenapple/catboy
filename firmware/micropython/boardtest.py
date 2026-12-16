"""
Bring-up tests for the handheld board, for MicroPython (SEEED_XIAO_RP2350
build: same RP2350A, 12 MHz crystal and 2 MB flash as the RP2354A; the Pico 2
build assumes 4 MB and its filesystem would wrap onto the firmware).

  uvx mpremote cp firmware/micropython/boardtest.py :
  uvx mpremote exec "import boardtest as t; t.power()"
  uvx mpremote exec "import boardtest as t; t.lcd_test()"
  uvx mpremote exec "import boardtest as t; t.demo(30)"     # buttons on screen
  uvx mpremote exec "import boardtest as t; t.buttons(20)"  # buttons, no LCD
  uvx mpremote exec "import boardtest as t; t.beep()"
  uvx mpremote exec "import boardtest as t; t.wifi()"

Pin map: README.md, "GPIO" table.
"""
import time
import framebuf
import machine
from machine import ADC, PWM, SPI, UART, Pin, Timer

BUTTONS = {"UP": 16, "DOWN": 17, "LEFT": 18, "RIGHT": 19,
           "A": 12, "B": 13, "HOME": 14, "SELECT": 11}


# ------------------------------------------------------------------ power / ADC
def _avg(adc, n=32):
    return sum(adc.read_u16() for _ in range(n)) / n * 3.3 / 65535


def vbat():
    return _avg(ADC(Pin(29))) * 2          # 100k/100k divider


def temp_c():
    return 27 - (_avg(ADC(4)) - 0.706) / 0.001721


def power():
    chg = Pin(27, Pin.IN, Pin.PULL_UP)     # TP4054 CHRG, open drain
    print("cpu       %d MHz" % (machine.freq() // 1_000_000))
    print("die temp  %.1f C" % temp_c())
    print("VBAT      %.2f V" % vbat())
    print("CHRG      %s" % ("low = charging" if chg.value() == 0 else "high = not charging (full / no battery)"))


# ------------------------------------------------------------------ buttons
def _button_pins():
    return {k: Pin(n, Pin.IN, Pin.PULL_UP) for k, n in BUTTONS.items()}


def buttons(seconds=20):
    pins = _button_pins()
    stuck = [k for k, p in pins.items() if p.value() == 0]
    print("at rest:", " ".join("%s=%d" % (k, p.value()) for k, p in pins.items()))
    if stuck:
        print("reading PRESSED at rest (short / solder bridge?):", stuck)
    print("press every button within %d s..." % seconds)
    last = {k: p.value() for k, p in pins.items()}
    seen = set()
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < seconds * 1000:
        for k, p in pins.items():
            v = p.value()
            if v != last[k]:
                last[k] = v
                if v == 0 and k not in seen:
                    seen.add(k)
                    print("  ", k)
        if len(seen) == len(pins):
            break
        time.sleep_ms(5)
    print("worked:", sorted(seen))
    print("not seen:", sorted(set(pins) - seen))


# ------------------------------------------------------------------ display
# LS032B7DD02: 336 pixels per line, 536 lines.  One line on the wire is
# [6 mode bits | 10-bit address, LSB first][336 data bits][6 dummy] and the
# frame ends with 16 dummy clocks, so with the 6-bit mode/dummy and 10-bit
# address sharing two bytes every line is 44 bytes and the whole frame is one
# buffer with a framebuf over the 42 data bytes of each line.
PW, PH, STRIDE = 336, 536, 44
LW, LH = PH, PW                            # landscape, as the panel is used


def _rev10(n):
    r = 0
    for i in range(10):
        r = (r << 1) | ((n >> i) & 1)
    return r


class LCD:
    def __init__(self, baud=1_000_000, rot=0):
        self.scs = Pin(4, Pin.OUT, value=0)
        try:
            self.disp = Pin(7, Pin.OUT, value=0, drive=Pin.DRIVE_3)   # 12 mA: 1 nF on DISP
        except (AttributeError, TypeError, ValueError):
            self.disp = Pin(7, Pin.OUT, value=0)
        self.com = Pin(6, Pin.OUT, value=0)
        # GPIO0 is unconnected: give it to the SPI as MISO so the default (GPIO4 = SCS) isn't taken
        self.spi = SPI(0, baudrate=baud, polarity=0, phase=0, bits=8, firstbit=SPI.MSB,
                       sck=Pin(2), mosi=Pin(3), miso=Pin(0))
        self.buf = bytearray(PH * STRIDE + 2)
        for ln in range(1, PH + 1):        # header before line ln (1-based)
            a = _rev10(ln)
            self.buf[STRIDE * (ln - 1)] = a >> 8
            self.buf[STRIDE * (ln - 1) + 1] = a & 0xFF
        self.fb = framebuf.FrameBuffer(memoryview(self.buf)[2:], PW, PH, framebuf.MONO_HLSB, STRIDE * 8)
        self.rot = rot
        self.timer = None

    # --- panel control
    def _xfer(self, data):
        self.scs.value(1)
        time.sleep_us(3)
        self.spi.write(data)
        time.sleep_us(1)
        self.scs.value(0)
        time.sleep_us(1)

    def clear(self):                       # M2: all clear (white)
        self._xfer(b"\x20\x00")

    def on(self, show=False):              # show=True: send the buffer before DISP goes high (no blank flash)
        self.clear()
        if show:
            self.show()
        self.disp.value(1)
        if self.timer is None:             # EXTCOMIN: 2 Hz square wave (EXTMODE = H)
            self.timer = Timer(freq=4, mode=Timer.PERIODIC, callback=lambda t: self.com.toggle())

    def off(self):
        self.clear()
        self.disp.value(0)
        if self.timer:
            self.timer.deinit()
            self.timer = None
        self.com.value(0)

    def show(self, first=0, last=PH - 1):  # send panel lines first..last (0-based)
        a, b = STRIDE * first, STRIDE * (last + 1)
        h0, t0, t1 = self.buf[a], self.buf[b], self.buf[b + 1]
        self.buf[a] = h0 | 0x80            # M0: data update
        self.buf[b] = self.buf[b + 1] = 0  # trailing dummy instead of the next line's address
        self._xfer(memoryview(self.buf)[a:b + 2])
        self.buf[a], self.buf[b], self.buf[b + 1] = h0, t0, t1

    # --- drawing in landscape coordinates (536 x 336); 1 = white, 0 = black
    def rect(self, x, y, w, h, c, fill=True):
        if self.rot:
            col, row = y, LW - x - w
        else:
            col, row = LH - y - h, x
        (self.fb.fill_rect if fill else self.fb.rect)(col, row, h, w, c)

    def rows(self, x, w):                  # panel lines covering landscape x..x+w-1
        return (LW - x - w, LW - x - 1) if self.rot else (x, x + w - 1)

    def text(self, s, x, y, scale=1, c=0):
        w = len(s) * 8
        tmp = framebuf.FrameBuffer(bytearray(w), w, 8, framebuf.MONO_HLSB)
        tmp.text(s, 0, 0, 1)
        for ty in range(8):
            for tx in range(w):
                if tmp.pixel(tx, ty):
                    self.rect(x + tx * scale, y + ty * scale, scale, scale, c)


def _pattern(d):
    d.fb.fill(1)
    for i in range(4):                     # border
        d.rect(i * 2, i * 2, LW - i * 4, LH - i * 4, 0, fill=False)
    d.text("CATBOY", 24, 22, 3)
    d.text("RP2354A board test", 24, 58, 2)
    d.text("VBAT %.2f V  die %.0f C" % (vbat(), temp_c()), 24, 82, 2)
    for i in range(0, 496, 16):            # checker band
        for j in range(0, 32, 16):
            d.rect(20 + i, 292 + j, 8, 8, 0)
            d.rect(28 + i, 300 + j, 8, 8, 0)
    for w in range(1, 9):                  # 1..8 px lines
        d.rect(24 + (w - 1) * 22, 230, w, 50, 0)


# landscape button layout: (x, y, w, h)
_BOXES = {"UP": (70, 120, 44, 44), "DOWN": (70, 212, 44, 44), "LEFT": (24, 166, 44, 44),
          "RIGHT": (116, 166, 44, 44), "SELECT": (210, 210, 52, 26), "HOME": (274, 210, 52, 26),
          "B": (384, 186, 52, 52), "A": (452, 150, 52, 52)}


def _box(d, k, pressed):
    x, y, w, h = _BOXES[k]
    d.rect(x, y, w, h, 1)
    d.rect(x, y, w, h, 0, fill=pressed)
    d.text(k[:3] if len(k) > 4 else k, x + 4, y + h // 2 - 4, 1, 1 if pressed else 0)


def lcd_test(rot=0, hold=10):
    d = LCD(rot=rot)
    d.on()
    _pattern(d)
    t = time.ticks_ms()
    d.show()
    print("full frame sent in %d ms" % time.ticks_diff(time.ticks_ms(), t))
    time.sleep(hold)
    return d


def demo(seconds=30, rot=0):
    d = LCD(rot=rot)
    d.on()
    _pattern(d)
    d.rect(16, 104, 504, 120, 1)           # room for the buttons
    d.text("press the buttons", 200, 118, 2)
    pins = _button_pins()
    state = {k: 0 for k in pins}
    for k in pins:
        _box(d, k, 0)
    d.show()
    seen = set()
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < seconds * 1000:
        for k, p in pins.items():
            v = 1 - p.value()
            if v != state[k]:
                state[k] = v
                if v:
                    seen.add(k)
                _box(d, k, v)
                x, _, w, _ = _BOXES[k]
                d.show(*d.rows(x, w))      # only the lines under that box
        time.sleep_ms(10)
    print("worked:", sorted(seen), " not seen:", sorted(set(pins) - seen))
    return d


# ------------------------------------------------------------------ speaker
def beep(notes=(523, 659, 784, 1047), ms=150, duty=0.5):
    p = PWM(Pin(20), freq=notes[0], duty_u16=0)
    try:
        for f in notes:
            p.freq(f)
            p.duty_u16(int(65535 * duty))
            time.sleep_ms(ms)
    finally:
        p.duty_u16(0)
        p.deinit()
        Pin(20, Pin.OUT, value=0)


# ------------------------------------------------------------------ Wi-Fi (ESP-12F, AT firmware)
def _at(u, cmd, wait=1000):
    u.read()
    u.write(cmd + "\r\n")
    out = b""
    t = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t) < wait:
        if u.any():
            out += u.read()
            if b"OK" in out or b"ERROR" in out:
                break
        time.sleep_ms(10)
    return out


def wifi(keep_on=False):
    io0 = Pin(22, Pin.OUT, value=1)        # run from flash, not the ROM loader
    en = Pin(8, Pin.OUT, value=0)
    u = UART(1, 115200, tx=Pin(24), rx=Pin(25), timeout=50)
    time.sleep_ms(50)
    u.read()
    en.value(1)
    boot = b""
    t = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t) < 3000 and b"ready" not in boot:
        if u.any():
            boot += u.read()
        time.sleep_ms(20)
    print("after EN: %d bytes, 'ready' %s" % (len(boot), "seen" if b"ready" in boot else "NOT seen"))
    r = _at(u, "AT")
    print("AT ->", r)
    if b"OK" in r:
        print(_at(u, "AT+GMR").decode("utf-8", "replace"))
        print(_at(u, "AT+CWMODE=1"))
        r = _at(u, "AT+CWLAP", 8000)
        print("networks:", r.count(b"+CWLAP:"))
    if not keep_on:
        en.value(0)
    io0.init(Pin.IN)
