/*
 * hal.h — Hardware Abstraction Layer for the jukebox controller
 *
 * Implement these functions for your target MCU. jukebox.c calls only
 * these; no direct register access lives outside this interface.
 */

#ifndef HAL_H
#define HAL_H

#include <stdint.h>
#include <stdbool.h>

/* -------------------------------------------------------------------------
 * LED identifiers
 * ------------------------------------------------------------------------- */
typedef enum {
    LED_NOW   = 0,  /* "Now Playing" lamp  (PORTD4 on original) */
    LED_YOUR  = 1,  /* "Your Selection" lamp (PORTD5) */
    LED_RESET = 2,  /* "Press Reset" lamp  (PORTD6) */
    LED_ADD   = 3,  /* "Add Credit" lamp   (PORTD7) */
} Led;

/* -------------------------------------------------------------------------
 * Initialise all hardware. Call once before jukebox_run().
 * ------------------------------------------------------------------------- */
void hal_init(void);

/* -------------------------------------------------------------------------
 * Display
 * Provide 5 bytes of pre-encoded seven-segment data (active-low, same
 * bit order as the Rock-Ola 477 original):
 *   buf[0..1] = credits display (two digits)
 *   buf[2..4] = selection / now-playing display (three digits)
 * The HAL is responsible for multiplexing grids and segments.
 * ------------------------------------------------------------------------- */
void hal_display_update(const uint8_t buf[5]);

/* -------------------------------------------------------------------------
 * LEDs
 * ------------------------------------------------------------------------- */
void hal_led_set(Led led, bool on);

/* -------------------------------------------------------------------------
 * Keyboard scan
 * hal_kbd_grid() — return the currently active grid column (0-3)
 * hal_kbd_rows() — return bitmask of the three keyboard row inputs
 *                  bit0=KBD1, bit1=KBD2, bit2=KBD3 (active HIGH after
 *                  inversion; original PORTE pins are active LOW)
 * ------------------------------------------------------------------------- */
uint8_t hal_kbd_grid(void);
uint8_t hal_kbd_rows(void);

/* -------------------------------------------------------------------------
 * Coin input
 * Returns true for one call per coin inserted (debounce inside HAL).
 * ------------------------------------------------------------------------- */
bool hal_coin_inserted(void);

/* -------------------------------------------------------------------------
 * Mechanism sensors (all active HIGH after any inversion the HAL handles)
 * hal_home_sensor()    — true when carousel is at the home position
 * hal_encoder_active() — returns true while the encoder sensor is active
 *                        (low = slot present; HAL inverts so callers see active-HIGH)
 * hal_side_sensor()    — true = side B, false = side A
 * hal_scan_active()    — true while the scan lever is pressed
 * ------------------------------------------------------------------------- */
bool hal_home_sensor(void);
bool hal_encoder_active(void);
bool hal_side_sensor(void);
bool hal_scan_active(void);

/* -------------------------------------------------------------------------
 * Mechanism outputs
 * hal_motor_run(true)  — assert RUN signal (carousel rotates)
 * hal_play_trigger(true) — assert PLAY signal (pickup drops)
 * ------------------------------------------------------------------------- */
void hal_motor_run(bool run);
void hal_play_trigger(bool play);

/* -------------------------------------------------------------------------
 * Serial receive (optional — for PC-driven record selection)
 * Returns true and writes byte to *out if a byte is waiting.
 * ------------------------------------------------------------------------- */
bool hal_serial_rx(uint8_t *out);

/* -------------------------------------------------------------------------
 * Timing
 * hal_delay_short() — short busy delay (≈ one main-loop iteration worth,
 *                     ~1 ms is fine). Used to pace the main loop.
 * hal_signal_alive() — called once at startup (e.g. toggle a debug LED).
 * ------------------------------------------------------------------------- */
void hal_delay_short(void);
void hal_signal_alive(void);

#endif /* HAL_H */
