/* CH32V203 board layer for juke_core (pin map in board.h). */
#include "board.h"
#include "juke_core.h"

/* juke_core IN_* bit n (1..4) is read from MECH_IN[n - 1]; bit 0 (coin) is never set. */
static const uint8_t MECH_IN[4] = { PIN_SIDE, PIN_ENC, PIN_HOME, PIN_SCAN };
static const uint8_t ROWS[3] = { ROW_KBD1, ROW_KBD2, ROW_KBD3 };       /* IN bits 5..7 */

/* juke.asm PORTA bit 1..5 -> grid line; bit 2..5 -> keyboard column */
static const uint8_t GRIDS[5] = { GRID_FOR_BIT1, GRID_FOR_BIT2, GRID_FOR_BIT3, GRID_FOR_BIT4, GRID_FOR_BIT5 };
static const uint8_t COLS[4] = { COL_FOR_BIT2, COL_FOR_BIT3, COL_FOR_BIT4, COL_FOR_BIT5 };
/* juke.asm PORTB bit 0..7 -> segment (bit 3 unused) */
static const uint8_t SEGS[8] = { PIN_SEG_D, PIN_SEG_C, PIN_SEG_G, 0xFF, PIN_SEG_F, PIN_SEG_E, PIN_SEG_A, PIN_SEG_B };

/* juke.asm PORTD: RUN / PLAY are active high, lamps lit when low */
static const struct { uint8_t bit; uint8_t pin; uint8_t lit_low; } PORTD_PINS[] = {
    { 0, PIN_RUN, 0 }, { 1, PIN_PLAY, 0 },
    { 4, PIN_LAMP4, 1 }, { 5, PIN_LAMP5, 1 }, { 6, PIN_LAMP6, 1 }, { 7, PIN_LAMP7, 1 },
};
#define N_PORTD (sizeof PORTD_PINS / sizeof PORTD_PINS[0])

static uint64_t next_loop;
static uint64_t cols_changed;

uint8_t hal_inputs(void)
{
    /* Keyboard rows follow the column just selected: let the lines settle. */
    while ((int64_t)(SysTick->CNT - cols_changed) < (int64_t)Ticks_from_Us(KBD_SETTLE_US))
        ;
    uint8_t v = 0;
    for (unsigned i = 0; i < 4; i++)
        if (funDigitalRead(MECH_IN[i])) v |= 1u << (i + 1);
    for (unsigned i = 0; i < 3; i++)
        if (!funDigitalRead(ROWS[i])) v |= 1u << (i + 5);   /* row high = key down = PIC low */
    return v ^ IN_INVERT;
}

void hal_set_grid(uint8_t porta)
{
    /* PIC: a 0 bit selects the grid and its keyboard column. Board: high = on. */
    for (unsigned b = 1; b <= 5; b++)
        funDigitalWrite(GRIDS[b - 1], !((porta >> b) & 1));
    for (unsigned b = 2; b <= 5; b++)
        funDigitalWrite(COLS[b - 2], !((porta >> b) & 1));
    cols_changed = SysTick->CNT;
}

void hal_set_segs(uint8_t portb)
{
    for (unsigned b = 0; b < 8; b++)
        if (SEGS[b] != 0xFF)
            funDigitalWrite(SEGS[b], !((portb >> b) & 1));
}

void hal_set_portd(uint8_t portd)
{
    for (unsigned i = 0; i < N_PORTD; i++) {
        unsigned bit = (portd >> PORTD_PINS[i].bit) & 1;
        funDigitalWrite(PORTD_PINS[i].pin, PORTD_PINS[i].lit_low ? !bit : bit);
    }
}

void hal_set_alive(bool on) { funDigitalWrite(PIN_ALIVE, on); }

void hal_loop_start(void)
{
    while ((int64_t)(SysTick->CNT - next_loop) < 0)
        ;
    next_loop += Ticks_from_Us(LOOP_US);
}

void hal_scan_poll(void) { }

static void out_low(uint8_t pin, uint32_t mode)
{
    funDigitalWrite(pin, FUN_LOW);
    funPinMode(pin, mode);
}

static void board_init(void)
{
    funGpioInitAll();
    /* PD0/PD1 as GPIO (no crystal); SWD only, which frees PA15 / PB3 / PB4. */
    RCC->APB2PCENR |= RCC_AFIOEN;
    AFIO->PCFR1 = (AFIO->PCFR1 & ~AFIO_PCFR1_SWJ_CFG) | AFIO_PCFR1_SWJ_CFG_JTAGDISABLE | AFIO_PCFR1_PD01_REMAP;

    /* Everything off before it is driven: VFD dark, lamps off, RUN / PLAY low,
     * OUTEN low (STOP gated off, encoder timers held in reset). */
    out_low(PIN_OUTEN, GPIO_CFGLR_OUT_2Mhz_PP);
    for (unsigned i = 0; i < N_PORTD; i++)
        out_low(PORTD_PINS[i].pin, GPIO_CFGLR_OUT_2Mhz_PP);
    out_low(PIN_BONUS, GPIO_CFGLR_OUT_2Mhz_PP);
    for (unsigned i = 0; i < 5; i++)
        out_low(GRIDS[i], GPIO_CFGLR_OUT_2Mhz_PP);
    for (unsigned b = 0; b < 8; b++)
        if (SEGS[b] != 0xFF)
            out_low(SEGS[b], GPIO_CFGLR_OUT_2Mhz_PP);
    for (unsigned i = 0; i < 4; i++)
        out_low(COLS[i], GPIO_CFGLR_OUT_2Mhz_PP);
    out_low(PIN_ALIVE, GPIO_CFGLR_OUT_2Mhz_PP);
    funDigitalWrite(PIN_AUDIO, AUDIO_LEVEL);
    funPinMode(PIN_AUDIO, GPIO_CFGLR_OUT_2Mhz_PP);

    /* Keyboard rows: pulled down, a key pulls its row up through its diode. */
    for (unsigned i = 0; i < 3; i++) {
        funPinMode(ROWS[i], GPIO_CFGLR_IN_PUPD);
        funDigitalWrite(ROWS[i], FUN_LOW);
    }
    /* Mechanism inputs come from the CD4050's push-pull outputs. */
    for (unsigned i = 0; i < 4; i++)
        funPinMode(MECH_IN[i], GPIO_CFGLR_IN_FLOAT);
    funPinMode(PIN_PLAYIN, GPIO_CFGLR_IN_FLOAT);

    next_loop = SysTick->CNT;
}

int main(void)
{
    SystemInit();
    board_init();
    juke_set_free_play(FREE_PLAY);
    juke_init();
    funDigitalWrite(PIN_OUTEN, FUN_HIGH);   /* outputs live once the core has set PORTD */
    for (;;)
        juke_step();
}
