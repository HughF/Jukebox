#include "hal.h"

extern void jukebox_run(void);

int main(void)
{
    hal_init();
    jukebox_run();
}
