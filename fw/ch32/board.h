/*
 * board.h — CH32V203C8T6 pin map for the jukebox controller PCB (hw/).
 *
 * Matches hw/gen_capture.py (the netlist). Every board stage is
 * non-inverting as seen from here:
 *   VFD line / lamp GPIO high  -> that line at +9 V (lit)
 *   RUN / PLAY / OUTEN / AUDIO GPIO high -> the 9 V signal high
 *   inputs: CD4050 copies of the IC401 pin levels on #53560-A
 * juke_core works in PIC pin levels (juke.asm), so the HAL converts.
 */
#ifndef BOARD_H
#define BOARD_H

#include "ch32fun.h"

/* ---- VFD drivers (S705). Segments: juke.asm PORTB bit -> pin, 0 = lit. */
#define PIN_SEG_D PA0    /* PORTB bit 0 */
#define PIN_SEG_C PC15   /* bit 1 */
#define PIN_SEG_G PC14   /* bit 2 */
#define PIN_SEG_F PC13   /* bit 4 */
#define PIN_SEG_E PA1    /* bit 5 */
#define PIN_SEG_A PD0    /* bit 6 (OSC_IN as GPIO, AFIO PD01 remap) */
#define PIN_SEG_B PD1    /* bit 7 (OSC_OUT) */

/* Grid lines by S705 pin: record display GRID #1-#3 (S705-14/12/13) and the
 * two credit display grids (S705-10/11, order not known). */
#define PIN_VGRID1 PA6   /* S705-14 */
#define PIN_VGRID2 PA4   /* S705-12 */
#define PIN_VGRID3 PA5   /* S705-13 */
#define PIN_VGRID4 PA2   /* S705-10 */
#define PIN_VGRID5 PA3   /* S705-11 */

/*
 * juke.asm PORTA grid bit -> physical grid. The asm shows disp[0..1]
 * (credits) on bits 1/2 and the record digits disp[2], [3], [4] (left to
 * right) on bits 4, 3, 5. Record GRID #1 is assumed to be the left digit.
 * If digits come out in the wrong place, swap entries here: nothing else.
 */
#define GRID_FOR_BIT1 PIN_VGRID4   /* credit tens  */
#define GRID_FOR_BIT2 PIN_VGRID5   /* credit units */
#define GRID_FOR_BIT3 PIN_VGRID2   /* record middle digit (disp[3]) */
#define GRID_FOR_BIT4 PIN_VGRID1   /* record left digit   (disp[2]) */
#define GRID_FOR_BIT5 PIN_VGRID3   /* record right digit  (disp[4]) */

/* ---- Keyboard (S701 -> #52425-A P601, assuming the loom is 1:1).
 * Columns are driven high (3.3 V) one at a time in step with the grid;
 * rows read high through the key diodes, pulled down inside the CH32.
 * juke.asm columns are grid bits 2, 3, 4, 5. Any loom order is a table edit. */
#define PIN_KB2 PB3      /* S701-2 */
#define PIN_KB3 PB4      /* S701-3 */
#define PIN_KB4 PB5      /* S701-4 */
#define PIN_KB5 PB6      /* S701-5 */
#define PIN_KB6 PB7      /* S701-6 */
#define PIN_KB7 PB8      /* S701-7 */
#define PIN_KB8 PB9      /* S701-8 */
#define COL_FOR_BIT2 PIN_KB4   /* P601-4: keys 0 1 2 */
#define COL_FOR_BIT3 PIN_KB3   /* P601-3: keys 3 4   */
#define COL_FOR_BIT4 PIN_KB7   /* P601-7: keys 5 6 7 */
#define COL_FOR_BIT5 PIN_KB8   /* P601-8: keys 8 9 R */
#define ROW_KBD1     PIN_KB5   /* P601-5: keys 0 3 5 8 */
#define ROW_KBD2     PIN_KB6   /* P601-6: keys 1 4 6 9 */
#define ROW_KBD3     PIN_KB2   /* P601-2: keys 2 7 R   */

/* ---- Mechanism (IC401 pin levels through the CD4050) */
#define PIN_SIDE  PA7    /* IC401 pin 1  A-B     */
#define PIN_ENC   PB0    /* IC401 pin 4  ENCODER (556 #2 output) */
#define PIN_HOME  PB1    /* IC401 pin 3  HOME    */
#define PIN_SCAN  PB10   /* IC401 pin 26 SCAN    */
#define PIN_PLAYIN PB11  /* IC401 pin 2  PLAY (juke.asm does not read it) */

#define PIN_RUN   PB12   /* IC401 pin 20 RUN  */
#define PIN_PLAY  PB13   /* IC401 pin 19 STOP (juke.asm RD1 play pulse) */
#define PIN_OUTEN PB14   /* enables STOP gating (IC407-13) and the 556 timers */
#define PIN_AUDIO PB15   /* P704-9 AUDIO CONTROL */

/* ---- Lamps (S703), juke.asm PORTD bits, lit = low in the asm */
#define PIN_LAMP4 PA8    /* RD4 ERROR / reset & reselect, S703-1 */
#define PIN_LAMP5 PA10   /* RD5 YOUR SELECTION,            S703-4 */
#define PIN_LAMP6 PA11   /* RD6 RECORD PLAYING,            S703-5 */
#define PIN_LAMP7 PA12   /* RD7 ADD MORE COINS,            S703-6 */
#define PIN_BONUS PA15   /* BONUS LIGHTS ENABLE, S703-7 (not driven by juke.asm) */

#define PIN_ALIVE PB2
#define PIN_TX    PA9    /* USART1 TX on the programming header */

/*
 * Input polarity: juke_core wants the levels the 2017 PIC saw on the IC401
 * socket. Bring-up check (fw/README.md): juke.asm treats ENCODER low as "at
 * a slot" and HOME low as "home"; set a bit here (juke_core.h IN_* numbering)
 * for each input that turns out inverted.
 */
#define IN_INVERT   0x00u

/* AUDIO CONTROL level to hold on P704-9 (owner to measure the old Profit
 * Setter's level while a record plays). */
#define AUDIO_LEVEL 1

/* Free play: selections need no credit; credit digits stay blank. */
#define FREE_PLAY   1

/* PIC main loop measured in tools/golden: 929-936 cycles at 1 MHz. */
#define LOOP_US     933u

/* Settle time between selecting a keyboard column and reading the rows. */
#define KBD_SETTLE_US 20u

#endif
