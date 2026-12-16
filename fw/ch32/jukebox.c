/* CH32V203 board layer for juke_core. */
#include "board.h"
#include "juke_core.h"

/* juke_core IN_* bit n is read from IN_PINS[n - 1]; bit 0 (coin) is never set. */
static const uint8_t IN_PINS[7] = {
    PIN_SIDE, PIN_ENC, PIN_HOME,
    PIN_SCAN, PIN_KBD1, PIN_KBD2, PIN_KBD3,
};

static const struct { uint8_t bit; uint8_t pin; } PORTD_PINS[] = {
    { 0, PIN_RUN }, { 1, PIN_PLAY },
    { 4, PIN_LAMP4 }, { 5, PIN_LAMP5 }, { 6, PIN_LAMP6 }, { 7, PIN_LAMP7 },
};
#define N_PORTD (sizeof PORTD_PINS / sizeof PORTD_PINS[0])

static uint64_t next_loop;
static uint64_t grid_changed;

uint8_t hal_inputs(void)
{
    /* Keypad rows follow the grid just selected: let the lines settle. */
    while ((int64_t)(SysTick->CNT - grid_changed) < (int64_t)Ticks_from_Us(KBD_SETTLE_US))
        ;
    uint8_t v = 0;
    for (unsigned i = 0; i < 7; i++)
        if (funDigitalRead(IN_PINS[i])) v |= 1u << (i + 1);
    return v ^ IN_INVERT;
}

void hal_set_grid(uint8_t porta)
{
    uint32_t set = porta & GRID_MASK;
    GRID_PORT->BSHR = set | ((~set & GRID_MASK) << 16);
    grid_changed = SysTick->CNT;
}

void hal_set_segs(uint8_t portb)
{
    uint32_t set = (uint32_t)portb << SEG_SHIFT;
    SEG_PORT->BSHR = set | ((~set & (0xFFu << SEG_SHIFT)) << 16);
}

void hal_set_portd(uint8_t portd)
{
    for (unsigned i = 0; i < N_PORTD; i++)
        funDigitalWrite(PORTD_PINS[i].pin, (portd >> PORTD_PINS[i].bit) & 1);
}

void hal_set_alive(bool on) { funDigitalWrite(PIN_ALIVE, on); }

void hal_loop_start(void)
{
    while ((int64_t)(SysTick->CNT - next_loop) < 0)
        ;
    next_loop += Ticks_from_Us(LOOP_US);
}

void hal_scan_poll(void) { }

static void board_init(void)
{
    funGpioInitAll();
    /* Outputs low before they are driven (RUN/PLAY off). */
    hal_set_portd(0);
    for (unsigned i = 0; i < N_PORTD; i++)
        funPinMode(PORTD_PINS[i].pin, GPIO_CFGLR_OUT_10Mhz_PP);
    funPinMode(PIN_ALIVE, GPIO_CFGLR_OUT_2Mhz_PP);

    hal_set_segs(0xFF);
    hal_set_grid(0x3E);
    for (unsigned b = 1; b <= 5; b++)
        funPinMode((PA0 + b), GPIO_CFGLR_OUT_10Mhz_PP);
    for (unsigned b = 0; b < 8; b++)
        funPinMode((PB0 + SEG_SHIFT + b), GPIO_CFGLR_OUT_10Mhz_PP);

    /* Inputs pulled up, like the 2017 board's resistor pull-ups. */
    for (unsigned i = 0; i < 7; i++) {
        funPinMode(IN_PINS[i], GPIO_CFGLR_IN_PUPD);
        funDigitalWrite(IN_PINS[i], FUN_HIGH);
    }
    next_loop = SysTick->CNT;
}

int main(void)
{
    SystemInit();
    board_init();
    juke_set_free_play(FREE_PLAY);
    juke_init();
    for (;;)
        juke_step();
}
