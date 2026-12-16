// CatBoy: RP2354A (RP2350A die + 2 MB stacked QSPI flash), 12 MHz crystal.
// Pin functions live in src/board.h; this file only sets what the SDK needs.

#ifndef _BOARDS_CATBOY_H
#define _BOARDS_CATBOY_H

pico_board_cmake_set(PICO_PLATFORM, rp2350)

#define CATBOY
#define PICO_RP2350A 1

// no default UART / LED / I2C: stdio is USB only

#define PICO_BOOT_STAGE2_CHOOSE_W25Q080 1
#ifndef PICO_FLASH_SPI_CLKDIV
#define PICO_FLASH_SPI_CLKDIV 4
#endif

pico_board_cmake_set_default(PICO_FLASH_SIZE_BYTES, (2 * 1024 * 1024))
#ifndef PICO_FLASH_SIZE_BYTES
#define PICO_FLASH_SIZE_BYTES (2 * 1024 * 1024)
#endif

pico_board_cmake_set_default(PICO_RP2350_A2_SUPPORTED, 1)
#ifndef PICO_RP2350_A2_SUPPORTED
#define PICO_RP2350_A2_SUPPORTED 1
#endif

#endif
