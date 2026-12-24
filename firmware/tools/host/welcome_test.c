// Host-only button checks. Pass an optional title to print a PBM of the
// welcome screen. An empty title simulates the empty cartridge slot.
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "lcd.h"
#include "storage.h"
#include "ui.h"

settings_t settings;

// The test reads just the pixels, so the SPI line headers can be blank.
void lcd_region_init(uint8_t *buf, int first, int n) {
    assert(first == 0 && n == LCD_W);
    memset(buf, 0xff, LCD_REGION_BYTES(n));
}

int main(int argc, char **argv) {
    const uint8_t a = 1, select = 4, up = 64, down = 128;
    welcome_t m = welcome_open(true);
    assert(m.game);
    assert(welcome_input(&m, a) == WELCOME_WAIT);     // skipped the logo
    assert(welcome_input(&m, a) == WELCOME_WAIT);
    for (int i = 0; i < 1000; i++)
        assert(welcome_input(&m, 0) == WELCOME_WAIT && m.game);
    assert(welcome_input(&m, up) == WELCOME_WAIT && !m.game);
    assert(welcome_input(&m, up) == WELCOME_WAIT && !m.game);
    assert(welcome_input(&m, 0) == WELCOME_WAIT);
    assert(welcome_input(&m, down) == WELCOME_WAIT && m.game);
    assert(welcome_input(&m, 0) == WELCOME_WAIT);
    assert(welcome_input(&m, a) == WELCOME_GAME);
    assert(welcome_input(&m, 0) == WELCOME_WAIT);
    assert(welcome_input(&m, select) == WELCOME_WAIT && !m.game);
    assert(welcome_input(&m, 0) == WELCOME_WAIT);
    assert(welcome_input(&m, a) == WELCOME_CHRISTMAS);

    m = welcome_open(false);
    for (int i = 0; i < 1000; i++)
        assert(welcome_input(&m, 0) == WELCOME_WAIT);
    assert(welcome_input(&m, down) == WELCOME_WAIT && !m.game);
    assert(welcome_input(&m, 0) == WELCOME_WAIT);
    assert(welcome_input(&m, a) == WELCOME_CHRISTMAS);

    if (argc == 2) {
        static uint8_t buf[LCD_REGION_BYTES(LCD_W)];
        bool available = argv[1][0] != 0;
        m = welcome_open(available);
        welcome_draw(buf, &m, available ? argv[1] : "No ROM installed");
        printf("P1\n%d %d\n", LCD_W, LCD_H);
        for (int y = 0; y < LCD_H; y++) {
            for (int x = 0; x < LCD_W; x++)
                printf("%d ", !lcd_region_px_get(buf, 0, x, y));
            puts("");
        }
    }
    return 0;
}
