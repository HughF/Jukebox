/*
 * juke_core.h — Rock-Ola Max II (481) controller logic, transliterated from juke.asm.
 *
 * Every signal is at the level the PIC16F877 pin saw or drove, so a board
 * that reproduces the 2017 board's interface stages needs no polarity
 * changes here. The board HAL maps these bits to its own GPIOs.
 */
#ifndef JUKE_CORE_H
#define JUKE_CORE_H

#include <stdint.h>
#include <stdbool.h>

/* hal_inputs() bits — PIC pin levels, 1 = pin high */
#define IN_COIN  (1u << 0)  /* RA0: high = coin switch closed            */
#define IN_SIDE  (1u << 1)  /* RC0: high = side bit 1 (selection 1xx)    */
#define IN_ENC   (1u << 2)  /* RC1: low  = carousel at a record slot     */
#define IN_HOME  (1u << 3)  /* RC2: low  = carousel at home              */
#define IN_SCAN  (1u << 4)  /* RC3: low  = scan lever held               */
#define IN_KBD1  (1u << 5)  /* RE0: low  = key in row 1 on active column */
#define IN_KBD2  (1u << 6)  /* RE1 */
#define IN_KBD3  (1u << 7)  /* RE2 */

/* hal_set_portd() bits — PORTD latch image (outputs only) */
#define OUT_RUN    (1u << 0)  /* RD0: high = run carousel               */
#define OUT_PLAY   (1u << 1)  /* RD1: high = play pulse ("STOP" in asm) */
/* Lamps are lit when low. Profit Setter lamp names (P703) in brackets. */
#define OUT_LAMP4  (1u << 4)  /* RD4: "press reset"     (ERROR, P703-1)          */
#define OUT_LAMP5  (1u << 5)  /* RD5: digit entry       (YOUR SELECTION, P703-4) */
#define OUT_LAMP6  (1u << 6)  /* RD6: now-playing shown (RECORD PLAYING, P703-5) */
#define OUT_LAMP7  (1u << 7)  /* RD7: no credit         (ADD MORE COINS, P703-6) */
#define OUT_PORTD_MASK 0xF3u

/*
 * Grid byte: PORTA image, bits 1-5 = GRID1, GRID2, GRID4, GRID3, GRID5;
 * a 0 bit selects that grid. Keypad columns are the grid lines.
 * Segment byte: PORTB image, 0 = segment lit, bit 3 unused.
 */

/* Board HAL — supplied per target */
uint8_t hal_inputs(void);
void    hal_set_grid(uint8_t porta);
void    hal_set_segs(uint8_t portb);
void    hal_set_portd(uint8_t portd);
void    hal_set_alive(bool on);   /* RC5 */
void    hal_loop_start(void);     /* top of main: pace the loop          */
void    hal_scan_poll(void);      /* each pass of the scan-lever loop     */

void juke_init(void);
void juke_set_free_play(bool on);  /* call before juke_init */
void juke_step(void);             /* one pass of the asm's main loop      */

/* Deliberate departures from juke.asm (see fw/README.md); free play is another */
#define JUKE_CREDITS_MAX 99u

#endif
