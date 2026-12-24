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

function(add_emulator target)
    add_executable(${target} src/main.c src/lcd.c src/ui.c src/storage.c src/battery.c src/widescreen.c src/audio.c
        $ENV{PEANUT_GB_PATH}/examples/sdl2/minigb_apu/minigb_apu.c ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h)
    target_include_directories(${target} PRIVATE src ${CMAKE_CURRENT_BINARY_DIR} $ENV{PEANUT_GB_PATH} $ENV{PEANUT_GB_PATH}/examples/sdl2/minigb_apu)
    target_compile_definitions(${target} PRIVATE MINIGB_APU_AUDIO_FORMAT_S16SYS)
    if(DEFINED LCD_BAUD)                    # e.g. -DLCD_BAUD=2000000: test a slower display clock
        target_compile_definitions(${target} PRIVATE LCD_BAUD=${LCD_BAUD})
    endif()
    target_compile_options(${target} PRIVATE -O2 -Wall -Wno-unused-function)
    target_link_libraries(${target} pico_stdlib pico_multicore pico_flash hardware_flash hardware_adc hardware_pwm
                          hardware_spi hardware_dma hardware_vreg hardware_clocks)
    pico_set_binary_type(${target} copy_to_ram)   # run from SRAM: flash stays free for the ROM
    pico_enable_stdio_usb(${target} 1)
    pico_enable_stdio_uart(${target} 0)
    pico_add_extra_outputs(${target})
endfunction()

add_emulator(gb)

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

# The Christmas demo and the optional welcome screen both need One Cat
# by bowpixel. Keep the artwork local (see assets/README.md).
set(ONECAT_DIR ${CMAKE_CURRENT_LIST_DIR}/assets/onecat)
if(EXISTS "${ONECAT_DIR}/Tile.png" AND EXISTS "${ONECAT_DIR}/CatAnimations.aseprite")
    set(ONECAT_SOURCE "${ONECAT_DIR}")
    set(ONECAT_INPUTS "${ONECAT_DIR}/Tile.png" "${ONECAT_DIR}/CatAnimations.aseprite")
elseif(EXISTS "${ONECAT_DIR}/Tile32x32_2.zip")
    set(ONECAT_SOURCE "${ONECAT_DIR}/Tile32x32_2.zip")
    set(ONECAT_INPUTS "${ONECAT_SOURCE}")
endif()
if(ONECAT_SOURCE)
    message(STATUS "Building xmas and welcome with local One Cat sprites")
    add_custom_command(
        OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/onecat.h
        COMMAND python3 ${CMAKE_CURRENT_LIST_DIR}/tools/mkonecat.py "${ONECAT_SOURCE}" ${CMAKE_CURRENT_BINARY_DIR}/onecat.h
        DEPENDS ${CMAKE_CURRENT_LIST_DIR}/tools/mkonecat.py ${ONECAT_INPUTS}
        VERBATIM)
    set(XMAS_SOURCES src/xmas.c src/xmas_audio.c ${CMAKE_CURRENT_BINARY_DIR}/onecat.h)
    add_emulator(welcome)
    target_sources(welcome PRIVATE ${XMAS_SOURCES})
    target_compile_definitions(welcome PRIVATE CATBOY_WELCOME=1)

    add_executable(xmas ${XMAS_SOURCES} src/bootanim.c src/lcd.c src/storage.c src/ui.c src/audio.c
        $ENV{PEANUT_GB_PATH}/examples/sdl2/minigb_apu/minigb_apu.c
        ${CMAKE_CURRENT_BINARY_DIR}/font5x8.h)
    target_include_directories(xmas PRIVATE src ${CMAKE_CURRENT_BINARY_DIR} $ENV{PEANUT_GB_PATH}/examples/sdl2/minigb_apu)
    target_compile_definitions(xmas PRIVATE MINIGB_APU_AUDIO_FORMAT_S16SYS)
    target_compile_options(xmas PRIVATE -O2 -Wall)
    target_link_libraries(xmas pico_stdlib pico_flash hardware_flash hardware_spi hardware_dma hardware_pwm hardware_clocks)
    pico_enable_stdio_usb(xmas 1)
    pico_enable_stdio_uart(xmas 0)
    pico_add_extra_outputs(xmas)
else()
    message(STATUS "Skipping xmas and welcome (see assets/README.md for One Cat sprites)")
endif()
