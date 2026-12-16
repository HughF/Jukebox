# CH32V203C8T6 build. Needs ch32fun (CH32FUN, default ~/tools/ch32fun) and a
# RISC-V gcc on PATH (xpack riscv-none-elf-gcc works).
#   make            build jukebox.elf / .bin / .hex
#   make flash      program with minichlink (WCH-LinkE)
CH32FUN ?= $(HOME)/tools/ch32fun/ch32fun
TARGET := jukebox
TARGET_MCU := CH32V203
TARGET_MCU_PACKAGE := CH32V203C8T6
ADDITIONAL_C_FILES := ../core/juke_core.c
EXTRA_CFLAGS := -I. -I../core -Wall -Wextra -Wno-unused-parameter

include $(CH32FUN)/ch32fun.mk

all : $(TARGET).bin
flash : cv_flash
clean : cv_clean
