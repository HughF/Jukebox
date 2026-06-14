/*
 * hal_rp2040.c — RP2040 (Raspberry Pi Pico) HAL for the jukebox controller
 *
 * Pin assignments (all on-board GPIO numbers):
 *
 *  Segments (drive HIGH to turn segment ON — assumes ULN2803-style inverting driver):
 *    SEGA=GP0  SEGB=GP1  SEGC=GP2  SEGD=GP3
 *    SEGE=GP4  SEGF=GP5  SEGG=GP6
 *
 *  Grid select (drive LOW to activate grid — common-anode, ULN2803 on grid):
 *    GRID1=GP7  GRID2=GP8  GRID3=GP9  GRID4=GP10  GRID5=GP11
 *    (GRID1-4 also used as keyboard scan columns)
 *
 *  Status LEDs (active HIGH):
 *    LED_NOW=GP12  LED_YOUR=GP13  LED_RESET=GP14  LED_ADD=GP15
 *
 *  Inputs (all active LOW from mechanism; HAL returns active HIGH):
 *    COIN=GP16  KBD1=GP17  KBD2=GP18  KBD3=GP19
 *    SIDE=GP20  ENCODER=GP21  HOME=GP22  SCAN=GP26
 *
 *  Mechanism outputs (active HIGH):
 *    RUN=GP27  PLAY=GP28
 *
 *  Serial: USB CDC (no GPIO pins needed)
 */

#include "hal.h"

#include "pico/stdlib.h"
#include "pico/time.h"
#include "hardware/gpio.h"
#include "pico/stdio_usb.h"

/* -------------------------------------------------------------------------
 * Pin definitions
 * ------------------------------------------------------------------------- */
#define PIN_SEGA    0
#define PIN_SEGB    1
#define PIN_SEGC    2
#define PIN_SEGD    3
#define PIN_SEGE    4
#define PIN_SEGF    5
#define PIN_SEGG    6

static const uint8_t GRID_PIN[5] = { 7, 8, 9, 10, 11 };

#define PIN_LED_NOW     12
#define PIN_LED_YOUR    13
#define PIN_LED_RESET   14
#define PIN_LED_ADD     15

#define PIN_COIN        16
#define PIN_KBD1        17
#define PIN_KBD2        18
#define PIN_KBD3        19
#define PIN_SIDE        20
#define PIN_ENCODER     21
#define PIN_HOME        22
#define PIN_SCAN        26
#define PIN_RUN         27
#define PIN_PLAY        28

static const uint8_t LED_PIN[4] = {
    PIN_LED_NOW, PIN_LED_YOUR, PIN_LED_RESET, PIN_LED_ADD
};

/* -------------------------------------------------------------------------
 * Segment bit-to-GPIO mapping
 *
 * The Rock-Ola 477 original encodes segments into a PORTB byte:
 *   bit6=SEGA  bit7=SEGB  bit1=SEGC  bit0=SEGD
 *   bit5=SEGE  bit4=SEGF  bit2=SEGG
 * A 1 bit means the segment is ON (after ULN2803 inversion in the original).
 * We map each bit to a GPIO and drive HIGH to turn the segment on.
 * ------------------------------------------------------------------------- */
static void output_segments(uint8_t seg)
{
    gpio_put(PIN_SEGA, (seg >> 6) & 1);
    gpio_put(PIN_SEGB, (seg >> 7) & 1);
    gpio_put(PIN_SEGC, (seg >> 1) & 1);
    gpio_put(PIN_SEGD, (seg >> 0) & 1);
    gpio_put(PIN_SEGE, (seg >> 5) & 1);
    gpio_put(PIN_SEGF, (seg >> 4) & 1);
    gpio_put(PIN_SEGG, (seg >> 2) & 1);
}

/* -------------------------------------------------------------------------
 * Display multiplexing (background repeating timer, 1 ms per grid)
 * ------------------------------------------------------------------------- */
static volatile uint8_t _disp[5];
static volatile uint8_t _grid_idx = 0;

/* Keyboard snapshot updated by the timer while each grid is active */
static volatile uint8_t _kbd_grid = 0;
static volatile uint8_t _kbd_rows = 0;

#define GRID_PERIOD_US  1000  /* 1 ms per grid → 200 Hz per digit */

static bool display_timer_cb(struct repeating_timer *t)
{
    (void)t;

    /* Blank segments first, then deactivate old grid */
    output_segments(0);
    gpio_put(GRID_PIN[_grid_idx], 1); /* HIGH = grid off (active low) */

    _grid_idx = (_grid_idx + 1) % 5;

    /* Sample keyboard on grids 0-3 (4 columns × 3 rows = 12 keys) */
    if (_grid_idx < 4) {
        _kbd_grid = _grid_idx;
        /* Activate grid first, let lines settle, then read rows */
        gpio_put(GRID_PIN[_grid_idx], 0);
        busy_wait_us_32(10);
        uint8_t rows = 0;
        if (!gpio_get(PIN_KBD1)) rows |= 1; /* active LOW → invert */
        if (!gpio_get(PIN_KBD2)) rows |= 2;
        if (!gpio_get(PIN_KBD3)) rows |= 4;
        _kbd_rows = rows;
    } else {
        gpio_put(GRID_PIN[_grid_idx], 0);
    }

    output_segments(_disp[_grid_idx]);
    return true;
}

/* -------------------------------------------------------------------------
 * Coin debounce
 * The coin switch pulses active-LOW. We debounce with a counter updated
 * from hal_coin_inserted(), which is called every main-loop iteration.
 * ------------------------------------------------------------------------- */
#define COIN_DEBOUNCE_MS  20

static uint32_t _coin_last_ms  = 0;
static bool     _coin_armed    = true;

/* -------------------------------------------------------------------------
 * hal_init
 * ------------------------------------------------------------------------- */
void hal_init(void)
{
    stdio_usb_init();

    /* Segment outputs */
    for (int p = PIN_SEGA; p <= PIN_SEGG; p++) {
        gpio_init(p); gpio_set_dir(p, GPIO_OUT); gpio_put(p, 0);
    }

    /* Grid outputs (start all HIGH = inactive) */
    for (int i = 0; i < 5; i++) {
        gpio_init(GRID_PIN[i]); gpio_set_dir(GRID_PIN[i], GPIO_OUT);
        gpio_put(GRID_PIN[i], 1);
    }

    /* LED outputs */
    for (int i = 0; i < 4; i++) {
        gpio_init(LED_PIN[i]); gpio_set_dir(LED_PIN[i], GPIO_OUT);
        gpio_put(LED_PIN[i], 0);
    }

    /* Inputs with pull-ups (all active LOW) */
    const uint8_t inputs[] = {
        PIN_COIN, PIN_KBD1, PIN_KBD2, PIN_KBD3,
        PIN_SIDE, PIN_ENCODER, PIN_HOME, PIN_SCAN
    };
    for (size_t i = 0; i < sizeof(inputs); i++) {
        gpio_init(inputs[i]);
        gpio_set_dir(inputs[i], GPIO_IN);
        gpio_pull_up(inputs[i]);
    }

    /* Mechanism outputs */
    gpio_init(PIN_RUN);  gpio_set_dir(PIN_RUN,  GPIO_OUT); gpio_put(PIN_RUN,  0);
    gpio_init(PIN_PLAY); gpio_set_dir(PIN_PLAY, GPIO_OUT); gpio_put(PIN_PLAY, 0);

    /* Start display multiplexing timer */
    static struct repeating_timer _timer;
    add_repeating_timer_us(-GRID_PERIOD_US, display_timer_cb, NULL, &_timer);
}

/* -------------------------------------------------------------------------
 * HAL implementations
 * ------------------------------------------------------------------------- */

void hal_display_update(const uint8_t buf[5])
{
    for (int i = 0; i < 5; i++) _disp[i] = buf[i];
}

void hal_led_set(Led led, bool on)
{
    gpio_put(LED_PIN[(int)led], on ? 1 : 0);
}

uint8_t hal_kbd_grid(void) { return _kbd_grid; }
uint8_t hal_kbd_rows(void) { return _kbd_rows; }

bool hal_coin_inserted(void)
{
    if (!gpio_get(PIN_COIN)) {                  /* active LOW */
        uint32_t now = to_ms_since_boot(get_absolute_time());
        if (_coin_armed && (now - _coin_last_ms) >= COIN_DEBOUNCE_MS) {
            _coin_last_ms = now;
            _coin_armed = false;
            return true;
        }
    } else {
        _coin_armed = true;
    }
    return false;
}

bool hal_home_sensor(void)    { return !gpio_get(PIN_HOME);    }
bool hal_encoder_active(void) { return !gpio_get(PIN_ENCODER); }
bool hal_side_sensor(void)    { return !gpio_get(PIN_SIDE);    }
bool hal_scan_active(void)    { return !gpio_get(PIN_SCAN);    }

void hal_motor_run(bool run)    { gpio_put(PIN_RUN,  run ? 1 : 0); }
void hal_play_trigger(bool play){ gpio_put(PIN_PLAY, play ? 1 : 0); }

bool hal_serial_rx(uint8_t *out)
{
    int c = getchar_timeout_us(0);
    if (c == PICO_ERROR_TIMEOUT) return false;
    *out = (uint8_t)c;
    return true;
}

void hal_delay_short(void) { sleep_us(500); }

void hal_signal_alive(void)
{
    /* Blink LED_RESET twice to show we're alive */
    for (int i = 0; i < 2; i++) {
        gpio_put(PIN_LED_RESET, 1); sleep_ms(100);
        gpio_put(PIN_LED_RESET, 0); sleep_ms(100);
    }
}
