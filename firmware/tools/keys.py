"""
Play the handheld from the Mac keyboard while it has no switches fitted:
sends the pressed keys to the emulator over USB serial ('K' + JOYPAD mask,
on every change and 10x a second; the board releases everything if it hears
nothing for 0.5 s) and prints what the board prints (fps etc.).

  cd firmware && nix run "path:$PWD#keys" [-- port]

Arrows = D-pad, X = A, Z = B, Enter = START, Backspace / right Shift = SELECT,
Esc = menu (= holding HOME).
The little window has to have focus.
"""
import glob
import sys
import time

import pygame
import serial

A, B, SELECT, START, RIGHT, LEFT, UP, DOWN = (1 << i for i in range(8))
KEYMAP = {
    pygame.K_RIGHT: RIGHT, pygame.K_LEFT: LEFT, pygame.K_UP: UP, pygame.K_DOWN: DOWN,
    pygame.K_x: A, pygame.K_z: B, pygame.K_RETURN: START,
    pygame.K_BACKSPACE: SELECT, pygame.K_RSHIFT: SELECT,
}
NAMES = ["A", "B", "SELECT", "START", "RIGHT", "LEFT", "UP", "DOWN"]


def find_port():
    ports = sorted(glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/ttyACM*"))
    if not ports:
        sys.exit("no board found (USB serial port missing)")
    return ports[0]


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else find_port()
    ser = serial.Serial(port, 115200, timeout=0)
    print("connected to", port)
    pygame.init()
    screen = pygame.display.set_mode((470, 120))
    pygame.display.set_caption("catboy keys")
    font = pygame.font.SysFont(None, 24)
    mask, sent, last_send, line = 0, -1, 0.0, b""
    clock = pygame.time.Clock()
    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                ser.write(b"K\x00")
                return
            if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                ser.write(b"M")
            if ev.type in (pygame.KEYDOWN, pygame.KEYUP) and ev.key in KEYMAP:
                bit = KEYMAP[ev.key]
                mask = mask | bit if ev.type == pygame.KEYDOWN else mask & ~bit
        now = time.monotonic()
        if mask != sent or now - last_send > 0.1:
            ser.write(bytes([ord("K"), mask]))
            sent, last_send = mask, now
        data = ser.read(4096)
        if data:
            line += data
            *done, line = line.split(b"\n")
            for d in done:
                print(d.decode("utf-8", "replace").rstrip())
        screen.fill((240, 240, 232))
        held = " ".join(n for i, n in enumerate(NAMES) if mask >> i & 1) or "-"
        screen.blit(font.render("arrows, X=A, Z=B, Enter=START, Bksp=SELECT, Esc=menu", True, (0, 0, 0)), (12, 20))
        screen.blit(font.render("held: " + held, True, (0, 0, 0)), (12, 64))
        pygame.display.flip()
        clock.tick(120)


if __name__ == "__main__":
    main()
