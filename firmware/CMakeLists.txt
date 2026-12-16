cmake_minimum_required(VERSION 3.13)

# toolchain, SDK and Peanut-GB come from the Nix dev shell (flake.nix)
if(NOT DEFINED ENV{PICO_SDK_PATH} OR NOT DEFINED ENV{PEANUT_GB_PATH})
    message(FATAL_ERROR "run inside `nix develop` (PICO_SDK_PATH / PEANUT_GB_PATH unset)")
endif()
if(DEFINED ENV{PICOTOOL_CMAKE_DIR})
    set(picotool_DIR $ENV{PICOTOOL_CMAKE_DIR} CACHE PATH "picotool from nix")
endif()

set(PICO_BOARD catboy)
set(PICO_BOARD_HEADER_DIRS ${CMAKE_CURRENT_LIST_DIR}/boards)
set(PICO_PLATFORM rp2350-arm-s)
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)

project(catboy C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

# menu font: generated from Spleen 5x8 (BSD-2-Clause, nixpkgs) at build time
if(NOT DEFINED ENV{SPLEEN_BDF})
    message(FATAL_ERROR "SPLEEN_BDF unset: run inside `nix develop`")
endif()
add_custom_command(
    OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h
    COMMAND python3 ${CMAKE_CURRENT_LIST_DIR}/tools/mkfont.py $ENV{SPLEEN_BDF} ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h
    DEPENDS ${CMAKE_CURRENT_LIST_DIR}/tools/mkfont.py)

add_executable(gb src/main.c src/lcd.c src/ui.c src/storage.c src/battery.c src/widescreen.c src/audio.c $ENV{PEANUT_GB_PATH}/examples/sdl2/minigb_apu/minigb_apu.c ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h)
target_include_directories(gb PRIVATE src ${CMAKE_CURRENT_BINARY_DIR} $ENV{PEANUT_GB_PATH} $ENV{PEANUT_GB_PATH}/examples/sdl2/minigb_apu)
target_compile_definitions(gb PRIVATE MINIGB_APU_AUDIO_FORMAT_S16SYS)
if(DEFINED LCD_BAUD)                        # e.g. -DLCD_BAUD=2000000: test a slower display clock
    target_compile_definitions(gb PRIVATE LCD_BAUD=${LCD_BAUD})
endif()
target_compile_options(gb PRIVATE -O2 -Wall -Wno-unused-function)
target_link_libraries(gb pico_stdlib pico_multicore pico_flash hardware_flash hardware_adc hardware_pwm
                      hardware_spi hardware_dma hardware_vreg hardware_clocks)

pico_set_binary_type(gb copy_to_ram)       # run from SRAM: flash stays free for the ROM
pico_enable_stdio_usb(gb 1)
pico_enable_stdio_uart(gb 0)
pico_add_extra_outputs(gb)

# board test for freshly assembled boards (nix run .#boardtest): display
# patterns, buttons, speaker, battery, Wi-Fi module
add_executable(boardtest src/boardtest.c src/bootanim.c src/lcd.c src/battery.c src/storage.c src/ui.c src/audio.c ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h)
target_include_directories(boardtest PRIVATE src ${CMAKE_CURRENT_BINARY_DIR})
target_compile_options(boardtest PRIVATE -O2 -Wall)
target_link_libraries(boardtest pico_stdlib pico_flash hardware_flash hardware_spi hardware_dma hardware_pwm hardware_adc hardware_uart hardware_clocks)
pico_enable_stdio_usb(boardtest 1)
pico_enable_stdio_uart(boardtest 0)
pico_add_extra_outputs(boardtest)

# display SPI speed sweep (find the fastest clean SCLK for a panel)
add_executable(lcdspeed src/lcdspeed.c src/lcd.c ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h)
target_include_directories(lcdspeed PRIVATE src ${CMAKE_CURRENT_BINARY_DIR})
target_link_libraries(lcdspeed pico_stdlib hardware_spi hardware_dma hardware_clocks)
pico_enable_stdio_usb(lcdspeed 1)
pico_enable_stdio_uart(lcdspeed 0)
pico_add_extra_outputs(lcdspeed)

# Christmas demo (nix run .#xmas): snow, a cat choir, a QR code to the repo.
# Needs "One Cat" by bowpixel, which may be used but not redistributed: it is
# not in the repo; put the zip in assets/onecat/ (see assets/README.md) and
# the build converts it into the build directory.
set(ONECAT_ZIP ${CMAKE_CURRENT_LIST_DIR}/assets/onecat/Tile32x32_2.zip)
if(EXISTS ${ONECAT_ZIP})
    add_custom_command(
        OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/onecat.h
        COMMAND python3 ${CMAKE_CURRENT_LIST_DIR}/tools/mkonecat.py ${ONECAT_ZIP} ${CMAKE_CURRENT_BINARY_DIR}/onecat.h
        DEPENDS ${CMAKE_CURRENT_LIST_DIR}/tools/mkonecat.py ${ONECAT_ZIP})
    add_executable(xmas src/xmas.c src/xmas_audio.c src/bootanim.c src/lcd.c src/storage.c src/ui.c src/audio.c
        $ENV{PEANUT_GB_PATH}/examples/sdl2/minigb_apu/minigb_apu.c
        ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h ${CMAKE_CURRENT_BINARY_DIR}/onecat.h)
    target_include_directories(xmas PRIVATE src ${CMAKE_CURRENT_BINARY_DIR} $ENV{PEANUT_GB_PATH}/examples/sdl2/minigb_apu)
    target_compile_definitions(xmas PRIVATE MINIGB_APU_AUDIO_FORMAT_S16SYS)
    target_compile_options(xmas PRIVATE -O2 -Wall)
    target_link_libraries(xmas pico_stdlib pico_flash hardware_flash hardware_spi hardware_dma hardware_pwm hardware_clocks)
    pico_enable_stdio_usb(xmas 1)
    pico_enable_stdio_uart(xmas 0)
    pico_add_extra_outputs(xmas)
else()
    message(STATUS "xmas (Christmas demo) skipped: put Tile32x32_2.zip from https://bowpixel.itch.io/one-cat in assets/onecat/")
endif()
