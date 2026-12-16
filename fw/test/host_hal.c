/* Host HAL: forwards juke_core's HAL calls to callbacks set from Python. */
#include "juke_core.h"

typedef uint8_t (*in_fn)(void);
typedef void    (*out_fn)(int port, int value);
typedef void    (*tick_fn)(int kind);

static in_fn   cb_in;
static out_fn  cb_out;
static tick_fn cb_tick;

void host_set_callbacks(in_fn i, out_fn o, tick_fn t) { cb_in = i; cb_out = o; cb_tick = t; }

uint8_t hal_inputs(void)          { return cb_in(); }
void    hal_set_grid(uint8_t v)   { cb_out('A', v); }
void    hal_set_segs(uint8_t v)   { cb_out('B', v); }
void    hal_set_portd(uint8_t v)  { cb_out('D', v); }
void    hal_set_alive(bool on)    { cb_out('C', on ? 0x20 : 0); }
void    hal_loop_start(void)      { cb_tick(0); }
void    hal_scan_poll(void)       { cb_tick(1); }
