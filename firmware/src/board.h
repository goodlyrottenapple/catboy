// Pin map (README.md, "GPIO" table)
#pragma once

// Sharp LS032B7DD02 on SPI0
#define LCD_SPI       spi0
#define PIN_LCD_SCK   2
#define PIN_LCD_MOSI  3
#define PIN_LCD_SCS   4     // chip select, active HIGH
#define PIN_LCD_COM   6     // EXTCOMIN (EXTMODE = H)
#define PIN_LCD_DISP  7     // display on

// buttons: active low, internal pull-ups
#define PIN_BTN_UP     16
#define PIN_BTN_DOWN   17
#define PIN_BTN_LEFT   18
#define PIN_BTN_RIGHT  19
#define PIN_BTN_A      12
#define PIN_BTN_B      13
#define PIN_BTN_HOME   14
#define PIN_BTN_SELECT 11

#define PIN_SPEAKER   20
#define PIN_VBAT_ADC  29    // 1/2 divider
#define PIN_CHRG      27    // TP4054 CHRG, open drain

