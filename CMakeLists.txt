cmake_minimum_required(VERSION 3.13)

# PICO_SDK_PATH must be set in the environment or passed on the cmake command line:
#   cmake -DPICO_SDK_PATH=/path/to/pico-sdk ..
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)

project(jukebox C CXX ASM)
set(CMAKE_C_STANDARD 11)
set(CMAKE_CXX_STANDARD 17)

pico_sdk_init()

add_executable(jukebox
    main.c
    jukebox.c
    hal_rp2040.c
)

target_include_directories(jukebox PRIVATE ${CMAKE_CURRENT_SOURCE_DIR})

target_link_libraries(jukebox
    pico_stdlib
    pico_time
    hardware_gpio
)

# Serial via USB CDC (no UART pins consumed)
pico_enable_stdio_usb(jukebox 1)
pico_enable_stdio_uart(jukebox 0)

# Generate .uf2, .bin, .hex alongside the ELF
pico_add_extra_outputs(jukebox)
