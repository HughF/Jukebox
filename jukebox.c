/*
 * jukebox.c — Rock-Ola 477 controller, ported from juke.asm (PIC16F877)
 *
 * To port to a new MCU, implement the functions in hal.h. All hardware
 * access is isolated behind those calls; this file contains only logic.
 */

#include <stdint.h>
#include <stdbool.h>
#include "hal.h"

/* -------------------------------------------------------------------------
 * Queue storage: circular buffer in RAM, 0xa0..0xff (96 slots)
 * Each entry is a carousel position byte with bit 7 = side (1=B, 0=A).
 * ------------------------------------------------------------------------- */
#define QUEUE_BASE  0
#define QUEUE_SIZE  96

static uint8_t queue_buf[QUEUE_SIZE];
static uint8_t q_front = 0;
static uint8_t q_back  = 0;
static uint8_t q_count = 0;

static void q_add(uint8_t cpos, bool side_b)
{
    uint8_t entry = cpos & 0x7F;
    if (side_b) entry |= 0x80;
    queue_buf[q_back] = entry;
    q_back = (q_back + 1) % QUEUE_SIZE;
}

static void q_get(uint8_t *cpos_out, bool *side_out)
{
    uint8_t entry = queue_buf[q_front];
    q_front = (q_front + 1) % QUEUE_SIZE;
    *side_out = (entry & 0x80) != 0;
    *cpos_out = entry & 0x7F;
}

/* -------------------------------------------------------------------------
 * Seven-segment encoding table (active-low, same as original)
 * Index 0-9 = digits, 10 = blank, 11-15 = misc symbols used by firmware
 * ------------------------------------------------------------------------- */
static const uint8_t SEG_TABLE[16] = {
    0x01, /* 0 */
    0xe5, /* 1 */
    0x22, /* 2 */
    0xa0, /* 3 */
    0xc4, /* 4 */
    0x90, /* 5 */
    0x10, /* 6 */
    0xc1, /* 7 */
    0x00, /* 8 */
    0x80, /* 9 */
    0x40, /* blank / space */
    0x14, /* b */
    0x13, /* E */
    0x24, /* r */
    0x12, /* G */
    0x52, /* - (dash) */
};
#define SEG_BLANK 0xFF
#define SEG_DASH  SEG_TABLE[15]

static uint8_t segs(uint8_t n) { return SEG_TABLE[n & 0x0F]; }

/* -------------------------------------------------------------------------
 * Display buffer: indices 0-1 = credits display, 2-4 = selection/now-playing
 * ------------------------------------------------------------------------- */
static uint8_t disp[5];

static void disp_credits(uint8_t credits)
{
    disp[0] = segs(credits / 10);
    disp[1] = segs(credits % 10);
}

static void disp_selection(uint8_t d1, uint8_t d2, uint8_t d3)
{
    disp[2] = segs(d1);
    disp[3] = segs(d2);
    disp[4] = segs(d3);
}

static void disp_clear_selection(void)
{
    disp[2] = SEG_BLANK;
    disp[3] = SEG_BLANK;
    disp[4] = SEG_BLANK;
}

/* -------------------------------------------------------------------------
 * Keyboard scan — returns 0xFF if no key pressed, 0x00-0x0A for a key.
 * HAL provides: hal_kbd_grid() (0-3) and hal_kbd_rows() (bitmask of 3 rows).
 * The original scan table maps grid+row to key number.
 * ------------------------------------------------------------------------- */
static const uint8_t KEY_TABLE[16] = {
    0xFF, /* 0x0: no key */
    0xFF,
    0xFF,
    0xFF,
    0x00, /* 4  */
    0x03, /* 5  */
    0x05, /* 6  */
    0x08, /* 7  */
    0x01, /* 8  */
    0x04, /* 9  */
    0x06, /* 10 */
    0x09, /* 11 */
    0x02, /* 12 */
    0xFF, /* 13 */
    0x07, /* 14 */
    0x0A, /* 15 = reset */
};

static uint8_t keycnt = 0;
static uint8_t last_key = 0xFF; /* 0xFF = no key held */

/* Returns 0xFF when no stable keypress, otherwise the key code. */
static uint8_t get_key(void)
{
    uint8_t grid = hal_kbd_grid();   /* 0-3 */
    uint8_t rows = hal_kbd_rows();   /* bit 0/1/2 */
    uint8_t scan = (grid << 2) | (rows & 0x03);
    /* third row maps to OR 0x0C like original */
    if (rows & 0x04) scan |= 0x0C;
    uint8_t key = KEY_TABLE[scan & 0x0F];

    if (key == 0xFF) {
        /* no press — run down debounce counter */
        if (keycnt > 0) keycnt--;
        last_key = 0xFF;
        return 0xFF;
    }

    /* key held — debounce */
    if (keycnt == 0) {
        last_key = key;
        keycnt = 0xF0;
        return key;
    }
    keycnt--;
    return 0xFF;
}

/* -------------------------------------------------------------------------
 * Carousel position calculation
 * 3-digit entry: dig1=side(1=A,2=B), dig2=tens, dig3=units
 * cpos = dig3*9 + dig2 + 1  (matches original asm arithmetic)
 * ------------------------------------------------------------------------- */
static uint8_t calc_cpos(uint8_t dig2, uint8_t dig3)
{
    return (uint8_t)(dig3 * 9 + dig2 + 1);
}

static bool calc_side(uint8_t dig1)
{
    return (dig1 & 1) != 0; /* odd dig1 = side B */
}

/* Reverse: given cpos+side, recover display digits for "now playing" */
static void calc_np_digits(uint8_t cpos, bool side_b,
                           uint8_t *d1, uint8_t *d2, uint8_t *d3)
{
    *d1 = side_b ? 2 : 1;
    uint8_t tmp = cpos;
    uint8_t tens = 0;
    while (tmp > 9) { tmp -= 10; tens++; }
    /* undo the +1 offset */
    if (tmp == 0) { tmp = 9; if (tens) tens--; }
    else tmp--;
    *d2 = tmp + 10; /* original offset kept: add 0x0a */
    *d3 = tens;
}

/* -------------------------------------------------------------------------
 * Main state machine
 * ------------------------------------------------------------------------- */

/* User-interaction state */
typedef enum {
    UMODE_IDLE      = 0,
    UMODE_DIG1      = 1,
    UMODE_DIG2      = 2,
    UMODE_DIG3      = 3,
    UMODE_BAD_INPUT = 4,
    UMODE_CONFIRM   = 5,
    UMODE_PROCESS   = 6,
} UMode;

/* Mechanism state */
typedef enum {
    MMODE_ROLLING      = 0, /* carousel in motion, not yet home */
    MMODE_AT_HOME      = 1, /* at home position, waiting for queue */
    MMODE_LEAVING_HOME = 2, /* started run, waiting for home to clear */
    MMODE_SEEKING      = 3, /* counting encoder pulses to target */
    MMODE_PLAY         = 4, /* at target, trigger play */
    MMODE_STOP         = 5, /* play pulse done, stop signal */
    MMODE_PLAYING      = 6, /* waiting for record to finish */
} MMode;

void jukebox_run(void)
{
    uint8_t credits  = 0;
    uint8_t coincnt  = 0;
    uint8_t playdly  = 0;
    uint8_t count    = 0;      /* encoder pulse count during seek */
    uint8_t dig1 = 0, dig2 = 0, dig3 = 0;
    uint8_t np_d1 = 0, np_d2 = 0, np_d3 = 0; /* now-playing digits */
    uint8_t cpos_target = 0;
    bool    side_target = false;
    bool    playing = false;

    /* confirm-display timer */
    uint8_t wait = 0, wait_l = 0;

    UMode umode = UMODE_IDLE;
    MMode mmode = MMODE_ROLLING;

    disp_clear_selection();
    disp_credits(0);
    hal_led_set(LED_ADD, false);
    hal_led_set(LED_NOW, false);
    hal_led_set(LED_RESET, true);
    hal_led_set(LED_YOUR, true);
    hal_signal_alive();

    for (;;) {
        /* --- multiplex display --- */
        hal_display_update(disp);

        /* --- keyboard --- */
        uint8_t key = get_key();
        bool    key_valid = (key != 0xFF);

        /* ----------------------------------------------------------------
         * Credit / coin handling
         * -------------------------------------------------------------- */
        if (credits == 0) hal_led_set(LED_ADD, false);

        if (coincnt > 0) coincnt--;
        if (hal_coin_inserted() && coincnt == 0) {
            credits++;
            coincnt = 0xFE;
            hal_led_set(LED_ADD, true);
            disp_credits(credits);
        }

        /* ----------------------------------------------------------------
         * Scan lever pass-through (while scan active, mirror HOME→RUN)
         * -------------------------------------------------------------- */
        while (hal_scan_active()) {
            hal_motor_run(!hal_home_sensor());
        }

        /* ----------------------------------------------------------------
         * User mode state machine
         * -------------------------------------------------------------- */
        if (umode == UMODE_IDLE) {
            if (credits > 0) umode = UMODE_DIG1;
        }

        if (umode == UMODE_DIG1) {
            hal_led_set(LED_YOUR, false);
            hal_led_set(LED_RESET, true);
            disp[2] = SEG_DASH;
            disp[3] = SEG_BLANK;
            disp[4] = SEG_BLANK;
            if (key_valid) {
                if (key == 0x0A) {                  /* reset */
                    umode = UMODE_DIG1;
                } else {
                    dig1 = key;
                    disp[2] = segs(dig1);
                    /* valid first digit: 1 or 2 only */
                    if (key == 0 || key >= 3) {
                        umode = UMODE_BAD_INPUT;
                    } else {
                        umode = UMODE_DIG2;
                    }
                }
            }
        }

        if (umode == UMODE_DIG2) {
            disp[3] = SEG_DASH;
            if (key_valid) {
                if (key == 0x0A) { umode = UMODE_DIG1; }
                else {
                    dig2 = key;
                    disp[3] = segs(dig2);
                    umode = UMODE_DIG3;
                }
            }
        }

        if (umode == UMODE_DIG3) {
            disp[4] = SEG_DASH;
            if (key_valid) {
                if (key == 0x0A) { umode = UMODE_DIG1; }
                else {
                    dig3 = key;
                    disp[4] = segs(dig3);
                    /* valid third digit: 0-7 */
                    if (key >= 8) {
                        umode = UMODE_BAD_INPUT;
                    } else {
                        umode = UMODE_CONFIRM;
                    }
                }
            }
        }

        if (umode == UMODE_CONFIRM) {
            /* Show selection for a short time then process */
            if (key_valid && key == 0x0A) {
                wait = 0;
                umode = UMODE_DIG1;
            } else {
                if (wait == 0) { wait = 10; wait_l = 0xFF; }
                if (wait == 1) { umode = UMODE_PROCESS; wait = 0; }
                else {
                    if (--wait_l == 0) { wait--; wait_l = 0xFF; }
                }
            }
        }

        if (umode == UMODE_BAD_INPUT) {
            hal_led_set(LED_RESET, false); /* light = "press reset" */
            if (key_valid && key == 0x0A) {
                hal_led_set(LED_RESET, true);
                umode = UMODE_DIG1;
            }
        }

        if (umode == UMODE_PROCESS) {
            uint8_t cpos = calc_cpos(dig2, dig3);
            bool    side = calc_side(dig1);
            q_add(cpos, side);
            if (q_count == 0) {
                q_get(&cpos_target, &side_target);
            }
            q_count++;
            credits--;
            disp_credits(credits);
            hal_led_set(LED_YOUR, true);
            disp_clear_selection();
            if (playing) {
                hal_led_set(LED_RESET, false);
                /* restore now-playing display */
                disp_selection(np_d1, np_d2, np_d3);
            }
            umode = UMODE_IDLE;
        }

        /* ----------------------------------------------------------------
         * Mechanism state machine
         * -------------------------------------------------------------- */
        if (mmode == MMODE_ROLLING) {
            if (hal_home_sensor()) mmode = MMODE_AT_HOME;
        }

        if (mmode == MMODE_AT_HOME) {
            if (q_count > 0) {
                mmode = MMODE_LEAVING_HOME;
                count = 0;
            }
        }

        if (mmode == MMODE_LEAVING_HOME) {
            hal_motor_run(true);
            if (!hal_home_sensor()) {
                hal_motor_run(false);
                mmode = MMODE_SEEKING;
            }
        }

        if (mmode == MMODE_SEEKING) {
            if (hal_home_sensor()) {
                mmode = MMODE_AT_HOME;
            } else if (hal_encoder_active()) {
                /* clear now-playing display when previous record finishes */
                if (playing) {
                    playing = false;
                    hal_led_set(LED_RESET, true);
                    disp_clear_selection();
                }
                count++;
                if (count == cpos_target) {
                    bool side_match = (side_target == hal_side_sensor());
                    if (side_match) {
                        mmode = MMODE_PLAY;
                    } else {
                        /* wrong side — keep going for next revolution */
                        mmode = MMODE_SEEKING + 3; /* MMODE_PLAYING */
                        mmode = MMODE_PLAYING;
                    }
                }
            }
        }

        if (mmode == MMODE_PLAY) {
            calc_np_digits(cpos_target, side_target, &np_d1, &np_d2, &np_d3);
            if (credits == 0) {
                hal_led_set(LED_RESET, false);
                disp_selection(np_d1, np_d2, np_d3);
            }
            playing = true;
            hal_play_trigger(true);
            /* hold play pulse until playdly wraps */
            if (playdly-- == 0) {
                playdly = 0xFF;
            }
            if (playdly == 1) {
                mmode = MMODE_STOP;
            }
        }

        if (mmode == MMODE_STOP) {
            if (q_count > 0) q_count--;
            if (q_count > 0) q_get(&cpos_target, &side_target);
            hal_play_trigger(false);
            mmode = MMODE_PLAYING;
        }

        if (mmode == MMODE_PLAYING) {
            /* Original: btfss PORTC,1 / goto mmoden6
             * Sensor goes inactive (high) when record finishes. */
            if (!hal_encoder_active()) {
                mmode = MMODE_SEEKING;
            }
        }

        /* ----------------------------------------------------------------
         * Optional: receive carousel position over serial (disabled by
         * default — enable hal_serial_rx() in hal.h and uncomment below)
         * -------------------------------------------------------------- */
        /*
        uint8_t rx;
        if (hal_serial_rx(&rx)) {
            uint8_t cpos = rx & 0x7F;
            if (cpos < 81) {
                bool side = (rx & 0x80) != 0;
                q_add(cpos, side);
                if (q_count == 0) q_get(&cpos_target, &side_target);
                q_count++;
            }
        }
        */

        hal_delay_short();
    }
}
