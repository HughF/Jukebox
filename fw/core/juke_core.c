/*
 * juke_core.c — transliteration of juke.asm (PIC16F877, 2017).
 *
 * Kept deliberately close to the asm: same variables, same block order,
 * 8-bit arithmetic. tools/golden runs juke.asm itself and compares every
 * output of this file against it, loop by loop. Asm labels are noted so
 * the two can be read side by side.
 */
#include "juke_core.h"

static uint8_t grid, disp[5], credits, umode, key, keycnt;
static uint8_t dig1, dig2, dig3, mmode, queue, cpos, side, count;
static uint8_t playdly, coincnt, npdig1, npdig2, npdig3, playing;
static uint8_t qfront, qback, cpos_p, side_p, wait, wait_l;
static uint8_t portd;
static bool    free_play;

void juke_set_free_play(bool on) { free_play = on; }

/* Idle = nobody typing a selection: when the now-playing number may show. */
static bool idle(void);

/* Queue lives at PIC RAM 0xA0-0xFF; indices keep the asm's pointers. */
static uint8_t qmem[0x60];

static const uint8_t KEYS[16] = {
    0xfa, 0xfb, 0xfc, 0xfd, 0x00, 0x03, 0x05, 0x08,
    0x01, 0x04, 0x06, 0x09, 0x02, 0xfe, 0x07, 0x0a,
};

static const uint8_t SEGS[16] = {
    0x01, 0xe5, 0x22, 0xa0, 0xc4, 0x90, 0x10, 0xc1,
    0x00, 0x80, 0x40, 0x14, 0x13, 0x24, 0x12, 0x52,
};

static uint8_t segs(uint8_t n) { return SEGS[n & 0x0f]; }

static void portd_set(uint8_t bits) { portd |= bits;  hal_set_portd(portd & OUT_PORTD_MASK); }
static void portd_clr(uint8_t bits) { portd &= ~bits; hal_set_portd(portd & OUT_PORTD_MASK); }

static void clear_sel(void) { disp[2] = 0xff; disp[3] = 0xff; disp[4] = 0xff; }

static void dispcreds(void)
{
    if (free_play) {                    /* no credits to show */
        disp[0] = 0xff;
        disp[1] = 0xff;
        return;
    }
    uint8_t m = 0, n = credits;
    bool c;
    do {                        /* dcloop */
        m++;
        c = n >= 10;
        n -= 10;
    } while (c);
    disp[1] = segs((uint8_t)(n + 10));
    disp[0] = segs((uint8_t)(m - 1));
}

static void calcpos(void)
{
    cpos = (uint8_t)(dig3 * 10 + dig2 + 1);
    side = dig1 & 1;
}

static void q_add(void)
{
    if (side & 1) cpos |= 0x80;
    qmem[qback - 0xa0] = cpos;
    if (++qback == 0) qback = 0xa0;
}

static void q_get(void)
{
    cpos_p = qmem[qfront - 0xa0];
    side_p = (cpos_p & 0x80) ? 1 : 0;
    cpos_p &= 0x7f;
    if (++qfront == 0) qfront = 0xa0;
}

static void calcnp(void)
{
    uint8_t t = cpos_p;
    npdig1 = 1;
    npdig3 = 0;
    if (!(side_p & 1)) npdig1++;
    for (;;) {                  /* nextten */
        bool c = t >= 10;
        t -= 10;
        if (!c || t == 0) break;
        npdig3++;
    }
    t--;                        /* below */
    npdig2 = (uint8_t)(t + 10);
}

static void dispnp(void)
{
    disp[2] = segs(npdig1);
    disp[3] = segs(npdig2);
    disp[4] = segs(npdig3);
}

static void getkey(void)
{
    uint8_t w = 0;
    if (!(grid & 0x04)) w = 0;
    if (!(grid & 0x08)) w = 1;
    if (!(grid & 0x10)) w = 2;
    if (!(grid & 0x20)) w = 3;
    uint8_t in = hal_inputs();
    if (!(in & IN_KBD1)) w |= 0x04;
    if (!(in & IN_KBD2)) w |= 0x08;
    if (!(in & IN_KBD3)) w |= 0x0c;
    uint8_t n = KEYS[w];
    if (!(n & 0x80)) {
        if (keycnt == 0) key = n;
        keycnt = 0xf0;
    }
    keycnt--;                   /* nopress */
    if (keycnt == 0xff) keycnt++;
}

void juke_init(void)
{
    grid = 0xfd;
    portd = 0xf0;
    hal_set_portd(portd & OUT_PORTD_MASK);
    credits = 0;
    dispcreds();
    keycnt = 0;
    key |= 0x80;
    umode = mmode = queue = playdly = coincnt = playing = wait = 0;
    qfront = qback = 0xa0;
    clear_sel();
    hal_set_alive(true);
}

void juke_step(void)
{
    hal_loop_start();                                   /* main */

    hal_set_segs(0xff);
    grid = (uint8_t)(grid << 1);    /* rlf grid, F — carry lands in bit 0, cleared below */
    grid |= 0x02;
    if (!(grid & 0x40)) grid &= ~0x02;
    grid &= ~0x01;
    hal_set_grid(grid & 0x3f);

    uint8_t w = grid;
    if (!(grid & 0x02)) w = disp[0];
    if (!(grid & 0x04)) w = disp[1];
    if (!(grid & 0x08)) w = disp[3];
    if (!(grid & 0x10)) w = disp[2];
    if (!(grid & 0x20)) w = disp[4];
    hal_set_segs(w);

    key |= 0x80;
    getkey();

    if (umode == 0 && credits != 0) umode = 1;          /* umoden0 */
    if (free_play && umode == 0 && !(key & 0x80)) umode = 1;  /* first key starts entry */

    if (credits == 0 && !free_play) portd_clr(OUT_LAMP7);  /* no ADD COINS in free play */
    if (coincnt != 0) coincnt--;
    if (hal_inputs() & IN_COIN) {
        if (coincnt == 0 && credits < JUKE_CREDITS_MAX) credits++;
        coincnt = 0xfe;
        portd_set(OUT_LAMP7);
        dispcreds();
    }                                                   /* nocoin */

    for (;;) {                                          /* chkscan */
        hal_scan_poll();
        uint8_t in = hal_inputs();
        if (in & IN_SCAN) break;
        if (!(in & IN_HOME)) portd_set(OUT_RUN);
        else                 portd_clr(OUT_RUN);
    }                                                   /* noscan */

    if (umode == 1) {
        portd_clr(OUT_LAMP5);
        portd_set(OUT_LAMP6);
        disp[3] = 0xff;
        disp[4] = 0xff;
        disp[2] = 0xfe;
        if (!(key & 0x80)) {
            if (key == 0x0a) {
                umode = 1;
            } else {                                    /* d1nr */
                dig1 = key;
                disp[2] = segs(key);
                if (key >= 3 || key == 0) umode = 4;
                else                      umode++;
                key |= 0x80;                            /* dig1bad */
            }
        }
    }                                                   /* umoden1 */

    if (umode == 2) {
        disp[3] = 0xfe;
        if (!(key & 0x80)) {
            if (key == 0x0a) {
                umode = 1;
            } else {                                    /* d2nr */
                dig2 = key;
                disp[3] = segs(key);
                key |= 0x80;
                umode++;
            }
        }
    }                                                   /* umoden2 */

    if (umode == 3) {
        disp[4] = 0xfe;
        if (!(key & 0x80)) {
            if (key == 0x0a) {
                umode = 1;
            } else {                                    /* d3nr */
                dig3 = key;
                disp[4] = segs(key);
                key |= 0x80;
                umode = (dig3 >= 8) ? 4 : 5;
            }
        }
    }                                                   /* umoden3 */

    if (umode == 5) {
        if (!(key & 0x80) && key == 0x0a) {
            wait = 0;
            umode = 1;
            key |= 0x80;
        }                                               /* tnor */
        if (wait == 0) { wait = 0x0a; wait_l = 0xff; }
        if (wait == 1) { umode = 6; wait = 0; }         /* chkwait */
        if (--wait_l == 0) { wait--; wait_l = 0xff; }   /* decwait */
    }                                                   /* umoden5 */

    if (umode == 6) {
        calcpos();
        q_add();
        if (queue == 0) q_get();
        queue++;
        if (!free_play) credits--;
        dispcreds();
        portd_set(OUT_LAMP5);
        umode = 0;
        clear_sel();
        if (playing & 1) {
            portd_clr(OUT_LAMP6);
            dispnp();
        }
    }                                                   /* umoden6 */

    if (umode == 4) {
        portd_clr(OUT_LAMP4);
        if (!(key & 0x80)) {
            if (key == 0x0a) {
                portd_set(OUT_LAMP4);
                umode = 1;
            }
            key |= 0x80;                                /* noreset */
        }
    }                                                   /* umoden4 */

    uint8_t in = hal_inputs();

    if (mmode == 0 && !(in & IN_HOME)) mmode++;         /* mmoden0 */

    if (mmode == 1 && queue != 0) {                     /* mmoden1 */
        mmode++;
        count = 0;
    }

    if (mmode == 2) {                                   /* mmoden2 */
        portd_set(OUT_RUN);
        if (in & IN_HOME) {
            portd_clr(OUT_RUN);
            mmode++;
        }
    }

    if (mmode == 3) {                                   /* mmoden3 */
        if (!(in & IN_HOME)) {
            mmode = 1;
        } else if (!(in & IN_ENC)) {                    /* nothome */
            if (playing & 1) {
                playing = 0;
                portd_set(OUT_LAMP6);
                if (!free_play || umode == 0)           /* don't wipe digits being typed */
                    clear_sel();
            }                                           /* notplay */
            count++;
            bool here = count == cpos_p;
            if (here) {
                bool pin_hi = (in & IN_SIDE) != 0;
                here = (side_p & 1) ? pin_hi : !pin_hi;
            }
            if (here) mmode++;                          /* pequ */
            else      mmode = 6;                        /* notequ */
        }
    }

    if (mmode == 4) {                                   /* mmoden4 */
        calcnp();
        if (idle()) {
            portd_clr(OUT_LAMP6);
            dispnp();
        }                                               /* norp */
        playing = 1;
        playdly--;
        portd_set(OUT_PLAY);
        if (playdly == 0) playdly = 0xff;
        if (playdly == 1) mmode++;                      /* skipdly */
    }

    if (mmode == 5) {                                   /* mmoden5 */
        queue--;
        if (queue != 0) q_get();
        portd_clr(OUT_PLAY);
        mmode++;
    }

    if (mmode == 6 && (in & IN_ENC)) mmode = 3;         /* mmoden6 */
}

/* Coin mode: the asm's own test (credits == 0 implies nobody is mid-entry).
 * Free play: credits stay 0, so ask the entry state directly. */
static bool idle(void)
{
    return free_play ? umode == 0 : credits == 0;
}
