/*
 * board.h — CH32V203C8T6 pin map for the jukebox board.
 *
 * PROVISIONAL: the PCB layout settles the final map. GRID sits on PA1-PA5
 * and segments on PB8-PB15 so the PIC's PORTA/PORTB images are single
 * register writes; PA0 is spare (it was COIN on the PIC).
 */
#ifndef BOARD_H
#define BOARD_H

#include "ch32fun.h"

/* Inputs (no coin input: the owner's unit is free play only) */
#define PIN_SIDE  PA6
#define PIN_ENC   PA7
#define PIN_HOME  PB0
#define PIN_SCAN  PB1
#define PIN_KBD1  PB3
#define PIN_KBD2  PB4
#define PIN_KBD3  PB5

/* Outputs. RUN and PLAY need board pull-downs: GPIOs float until init. */
#define PIN_RUN   PA8
#define PIN_PLAY  PB6
#define PIN_LAMP4 PB7
#define PIN_LAMP5 PA15
#define PIN_LAMP6 PC13   /* PC13-15: 3 mA, fine for driver inputs only */
#define PIN_LAMP7 PC14
#define PIN_ALIVE PC15

#define GRID_PORT   GPIOA   /* PA1-PA5 = PORTA image bits 1-5 */
#define GRID_MASK   0x003Eu
#define SEG_PORT    GPIOB   /* PB8-PB15 = PORTB image bits 0-7 */
#define SEG_SHIFT   8

/*
 * Input polarity: juke_core wants the PIC pin level. Set a bit here
 * (juke_core.h IN_* numbering) for each input whose board stage inverts
 * relative to the 2017 board, once the mechanism levels are measured.
 */
#define IN_INVERT   0x00u

/* Free play: selections need no credit; credit digits stay blank. */
#define FREE_PLAY   1

/* PIC main loop measured in tools/golden: 929-936 cycles at 1 MHz. */
#define LOOP_US     933u

/* Settle time between selecting a grid and reading the keypad rows. */
#define KBD_SETTLE_US 20u

#endif
