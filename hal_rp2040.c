/*
 * hal_rp2040.c — RP2040 (Raspberry Pi Pico) HAL for the jukebox controller
 *
 * Display: two MAX7219 LED drivers on SPI1, daisy-chained.
 *   U3 (CS on GP4) — 2-digit credits display (DIG0, DIG1)
 *   U4 (CS on GP5) — 3-digit selection/now-playing display (DIG0, DIG1, DIG2)
 *
 * Pin assignments:
 *
 *  SPI display (MAX7219 daisy-chain):
 *    SPI1 SCK = GP2   SPI1 TX = GP3   CS_U3 = GP4   CS_U4 = GP5
 *
 *  Status LEDs (active HIGH):
 *    LED_NOW=GP12  LED_YOUR=GP13  LED_RESET=GP14  LED_ADD=GP15
 *
 *  Inputs (all active LOW from hardware; HAL returns active HIGH):
 *    COIN=GP16  KBD1=GP17  KBD2=GP18  KBD3=GP19
 *    SIDE=GP20  ENCODER=GP21  HOME=GP22  SCAN=GP26
 *
 *  Keyboard column scan (shared with MAX7219 digit-select outputs):
 *    The MAX7219 DIG0-DIG3 pins drive the 4 keyboard columns directly.
 *    HAL tracks which column MAX7219 is currently scanning via its own
 *    multiplex cycle — we read the keyboard rows at ~1 ms intervals.
 *    Alternatively, the keyboard can be scanned independently via GP6-GP9
 *    (reassignable) if the MAX7219 columns are not accessible.
 *    See NOTE below.
 *
 *  Mechanism outputs (active HIGH):
 *    RUN=GP27  PLAY=GP28
 *
 * NOTE on keyboard scan with MAX7219:
 *   The MAX7219 multiplexes digit lines internally; we cannot easily read
 *   the keyboard rows in sync with it. The simplest solution is to use
 *   separate GPIO outputs (GP6-GP9) as dedicated keyboard column drivers,
 *   independent of the display. This costs 4 GPIOs but avoids timing
 *   complications. Wire keyboard columns to GP6-GP9 AND to MAX7219 DIG0-3
 *   through 100Ω isolation resistors.
 *
 *   Alternative: use a PIO state machine to time the keyboard scan with
 *   MAX7219's column outputs (advanced, not implemented here).
 */

#include "hal.h"

#include "pico/stdlib.h"
#include "pico/time.h"
#include "hardware/gpio.h"
#include "hardware/spi.h"
#include "pico/stdio_usb.h"

/* -------------------------------------------------------------------------
 * Pin definitions
 * ------------------------------------------------------------------------- */
#define PIN_SPI_SCK    2
#define PIN_SPI_TX     3
#define PIN_CS_U3      4   /* MAX7219 credits display (2 digits) */
#define PIN_CS_U4      5   /* MAX7219 selection display (3 digits) */

/* Dedicated keyboard column scan outputs (active LOW) */
#define PIN_KBD_COL0   6
#define PIN_KBD_COL1   7
#define PIN_KBD_COL2   8
#define PIN_KBD_COL3   9

#define PIN_LED_NOW    12
#define PIN_LED_YOUR   13
#define PIN_LED_RESET  14
#define PIN_LED_ADD    15

#define PIN_COIN       16
#define PIN_KBD1       17
#define PIN_KBD2       18
#define PIN_KBD3       19
#define PIN_SIDE       20
#define PIN_ENCODER    21
#define PIN_HOME       22
#define PIN_SCAN       26
#define PIN_RUN        27
#define PIN_PLAY       28

static const uint8_t LED_PIN[4] = {
    PIN_LED_NOW, PIN_LED_YOUR, PIN_LED_RESET, PIN_LED_ADD
};

static const uint8_t KBD_COL_PIN[4] = {
    PIN_KBD_COL0, PIN_KBD_COL1, PIN_KBD_COL2, PIN_KBD_COL3
};

/* -------------------------------------------------------------------------
 * MAX7219 register addresses
 * ------------------------------------------------------------------------- */
#define MAX_REG_NOOP        0x00
#define MAX_REG_DIGIT(n)    (0x01 + (n))  /* DIG0=0x01 .. DIG7=0x08 */
#define MAX_REG_DECODE      0x09
#define MAX_REG_INTENSITY   0x0A
#define MAX_REG_SCANLIMIT   0x0B
#define MAX_REG_SHUTDOWN    0x0C
#define MAX_REG_DISPTEST    0x0F

/*
 * MAX7219 segment encoding (no-decode mode, common cathode):
 * Byte bit layout: DP=7, A=6, B=5, C=4, D=3, E=2, F=1, G=0
 *
 * This table matches the indices used in jukebox.c's segs() function.
 * Index 0-9 = digits, 10 = blank, 11-15 = misc symbols.
 */
static const uint8_t SEG_TABLE[16] = {
    0x7E, /* 0: A,B,C,D,E,F          */
    0x30, /* 1: B,C                   */
    0x6D, /* 2: A,B,D,E,G             */
    0x79, /* 3: A,B,C,D,G             */
    0x33, /* 4: B,C,F,G               */
    0x5B, /* 5: A,C,D,F,G             */
    0x5F, /* 6: A,C,D,E,F,G           */
    0x70, /* 7: A,B,C                 */
    0x7F, /* 8: all                   */
    0x7B, /* 9: A,B,C,D,F,G           */
    0x00, /* blank                    */
    0x1F, /* b: C,D,E,F,G             */
    0x4F, /* E: A,D,E,F,G             */
    0x05, /* r: E,G                   */
    0x67, /* G: A,C,D,E,F             */
    0x01, /* - (dash): G only         */
};

/* Shadow of the last display state written */
static uint8_t _disp_shadow[5];

/* -------------------------------------------------------------------------
 * SPI helpers for MAX7219
 * ------------------------------------------------------------------------- */
#define SPI_INST  spi1
#define SPI_BAUD  10000000  /* 10 MHz — MAX7219 supports up to 10 MHz */

static inline void max_cs(uint cs_pin, bool active)
{
    gpio_put(cs_pin, active ? 0 : 1);  /* active LOW */
}

/* Write one register to a single MAX7219 */
static void max_write(uint cs_pin, uint8_t reg, uint8_t data)
{
    uint8_t buf[2] = { reg, data };
    max_cs(cs_pin, true);
    spi_write_blocking(SPI_INST, buf, 2);
    max_cs(cs_pin, false);
}

/* Write to both daisy-chained devices simultaneously.
 * U3 receives cmd3/data3; U4 receives cmd4/data4.
 * In a daisy chain, U4's data is shifted in first (it's farther from the MCU),
 * but since U3 DOUT→U4 DIN, we send U3's word first, then U4's word.
 * CS is shared (both /LOAD pins pulled together by the CS_U3 signal). */
static void max_write_both(uint8_t reg3, uint8_t d3, uint8_t reg4, uint8_t d4)
{
    uint8_t buf[4] = { reg3, d3, reg4, d4 };
    max_cs(PIN_CS_U3, true);
    spi_write_blocking(SPI_INST, buf, 4);
    max_cs(PIN_CS_U3, false);
}

static void max_init_one(uint cs_pin, uint8_t num_digits)
{
    max_write(cs_pin, MAX_REG_DISPTEST, 0x00); /* normal operation */
    max_write(cs_pin, MAX_REG_DECODE,   0x00); /* no BCD decode — raw segments */
    max_write(cs_pin, MAX_REG_INTENSITY,0x08); /* half brightness (0-15) */
    max_write(cs_pin, MAX_REG_SCANLIMIT,num_digits - 1);
    max_write(cs_pin, MAX_REG_SHUTDOWN, 0x01); /* normal operation */
    /* Blank all digits */
    for (uint8_t i = 0; i < num_digits; i++)
        max_write(cs_pin, MAX_REG_DIGIT(i), 0x00);
}

/* Update one digit on a MAX7219 (digit index 0-based from DIG0) */
static void max_set_digit(uint cs_pin, uint8_t digit_idx, uint8_t seg_byte)
{
    max_write(cs_pin, MAX_REG_DIGIT(digit_idx), seg_byte);
}

/* -------------------------------------------------------------------------
 * hal_display_update — called every main loop iteration with 5-byte buffer
 *   buf[0..1] = credits (2 digits: tens, units)
 *   buf[2..4] = selection / now-playing (3 digits: d1, d2, d3)
 *
 * The segment bytes in buf[] use the jukebox.c SEG_TABLE encoding
 * (inherited from original PIC design, active-low PORTB bits).
 * We need to translate them to MAX7219 format here.
 * ------------------------------------------------------------------------- */

/* Translate a jukebox.c-style segment byte (original PORTB encoding, active-low)
 * to MAX7219 no-decode byte (active-high, bit layout .ABCDEFG).
 *
 * Original PORTB encoding: bit6=SEGA, bit7=SEGB, bit1=SEGC, bit0=SEGD,
 *                          bit5=SEGE, bit4=SEGF, bit2=SEGG  (0=ON)
 * MAX7219 encoding:         bit6=A,   bit5=B,    bit4=C,    bit3=D,
 *                          bit2=E,    bit1=F,    bit0=G     (1=ON)
 */
static uint8_t portb_to_max7219(uint8_t pb)
{
    uint8_t mx = 0;
    if (!(pb & (1 << 6))) mx |= (1 << 6); /* A */
    if (!(pb & (1 << 7))) mx |= (1 << 5); /* B */
    if (!(pb & (1 << 1))) mx |= (1 << 4); /* C */
    if (!(pb & (1 << 0))) mx |= (1 << 3); /* D */
    if (!(pb & (1 << 5))) mx |= (1 << 2); /* E */
    if (!(pb & (1 << 4))) mx |= (1 << 1); /* F */
    if (!(pb & (1 << 2))) mx |= (1 << 0); /* G */
    return mx;
}

void hal_display_update(const uint8_t buf[5])
{
    /* Only push a digit if it changed */
    for (int i = 0; i < 5; i++) {
        if (buf[i] == _disp_shadow[i]) continue;
        _disp_shadow[i] = buf[i];
        uint8_t mx = portb_to_max7219(buf[i]);
        if (i < 2) {
            max_set_digit(PIN_CS_U3, i, mx);          /* credits: DIG0, DIG1 */
        } else {
            max_set_digit(PIN_CS_U4, i - 2, mx);      /* selection: DIG0, DIG1, DIG2 */
        }
    }
}

/* -------------------------------------------------------------------------
 * Keyboard scan
 * We drive one column LOW at a time and read the three row inputs.
 * Uses a repeating timer to advance the column independently of the main loop.
 * ------------------------------------------------------------------------- */
static volatile uint8_t _kbd_col  = 0;
static volatile uint8_t _kbd_rows = 0;

static bool kbd_timer_cb(struct repeating_timer *t)
{
    (void)t;
    /* Deactivate old column */
    gpio_put(KBD_COL_PIN[_kbd_col], 1);
    _kbd_col = (_kbd_col + 1) & 3;
    gpio_put(KBD_COL_PIN[_kbd_col], 0);

    /* Brief settle then read rows (active LOW from hardware) */
    busy_wait_us_32(20);
    uint8_t rows = 0;
    if (!gpio_get(PIN_KBD1)) rows |= 1;
    if (!gpio_get(PIN_KBD2)) rows |= 2;
    if (!gpio_get(PIN_KBD3)) rows |= 4;
    _kbd_rows = rows;
    return true;
}

uint8_t hal_kbd_grid(void) { return _kbd_col; }
uint8_t hal_kbd_rows(void) { return _kbd_rows; }

/* -------------------------------------------------------------------------
 * hal_init
 * ------------------------------------------------------------------------- */
void hal_init(void)
{
    stdio_usb_init();

    /* SPI1 for MAX7219 */
    spi_init(SPI_INST, SPI_BAUD);
    spi_set_format(SPI_INST, 8, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);
    gpio_set_function(PIN_SPI_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_SPI_TX,  GPIO_FUNC_SPI);

    /* CS pins (active low, start deasserted) */
    gpio_init(PIN_CS_U3); gpio_set_dir(PIN_CS_U3, GPIO_OUT); gpio_put(PIN_CS_U3, 1);
    gpio_init(PIN_CS_U4); gpio_set_dir(PIN_CS_U4, GPIO_OUT); gpio_put(PIN_CS_U4, 1);

    /* Initialise MAX7219 devices */
    max_init_one(PIN_CS_U3, 2); /* credits display: 2 digits */
    max_init_one(PIN_CS_U4, 3); /* selection display: 3 digits */

    /* LED outputs */
    for (int i = 0; i < 4; i++) {
        gpio_init(LED_PIN[i]); gpio_set_dir(LED_PIN[i], GPIO_OUT); gpio_put(LED_PIN[i], 0);
    }

    /* Keyboard column outputs (active LOW, start all HIGH = deselected) */
    for (int i = 0; i < 4; i++) {
        gpio_init(KBD_COL_PIN[i]); gpio_set_dir(KBD_COL_PIN[i], GPIO_OUT);
        gpio_put(KBD_COL_PIN[i], 1);
    }

    /* Inputs with pull-ups (active LOW) */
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

    /* Keyboard scan timer: 1 ms per column */
    static struct repeating_timer _kbd_timer;
    add_repeating_timer_us(-1000, kbd_timer_cb, NULL, &_kbd_timer);
}

/* -------------------------------------------------------------------------
 * HAL implementations
 * ------------------------------------------------------------------------- */

void hal_led_set(Led led, bool on)
{
    gpio_put(LED_PIN[(int)led], on ? 1 : 0);
}

bool hal_coin_inserted(void)
{
    static uint32_t last_ms = 0;
    static bool armed = true;
    if (!gpio_get(PIN_COIN)) {
        uint32_t now = to_ms_since_boot(get_absolute_time());
        if (armed && (now - last_ms) >= 20) {
            last_ms = now;
            armed = false;
            return true;
        }
    } else {
        armed = true;
    }
    return false;
}

bool hal_home_sensor(void)    { return !gpio_get(PIN_HOME);    }
bool hal_encoder_active(void) { return !gpio_get(PIN_ENCODER); }
bool hal_side_sensor(void)    { return !gpio_get(PIN_SIDE);    }
bool hal_scan_active(void)    { return !gpio_get(PIN_SCAN);    }

void hal_motor_run(bool run)     { gpio_put(PIN_RUN,  run  ? 1 : 0); }
void hal_play_trigger(bool play) { gpio_put(PIN_PLAY, play ? 1 : 0); }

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
    for (int i = 0; i < 2; i++) {
        gpio_put(PIN_LED_RESET, 1); sleep_ms(100);
        gpio_put(PIN_LED_RESET, 0); sleep_ms(100);
    }
}
