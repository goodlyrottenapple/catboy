# Boot: the cat splash (cat.bin from make_splash.py), then the RPG mockup
# (demo.py + assets/) on a loop.  mpremote's Ctrl-C stops the loop and gives
# the REPL back; the display stays on (EXTCOMIN keeps toggling from a timer).
import time

import boardtest as t

lcd = t.LCD()
try:
    with open("cat.bin", "rb") as f:
        for r in range(t.PH):
            f.readinto(memoryview(lcd.buf)[2 + t.STRIDE * r: 2 + t.STRIDE * r + t.PW // 8])
except OSError:
    lcd.fb.fill(1)
    lcd.text("no cat.bin", 200, 160, 2)
lcd.on(show=True)

try:
    import demo
    time.sleep(3)
    demo.load(lcd)
    demo.bars_close()
    time.sleep_ms(200)
    demo.run(None)
except KeyboardInterrupt:
    pass
except Exception as e:              # no demo / assets: keep the cat up
    import sys
    sys.print_exception(e)
