# Jukebox controller firmware (CH32V203)

Replacement for the 2017 PIC16F877 board (someone else's build; only its code survives) in the Rock-Ola Max II (model 481). `juke.asm`
at the repo root is the reference: the new firmware reproduces it exactly.

| Path | What |
|------|------|
| `core/juke_core.c` | `juke.asm` transliterated block by block; HAL in PIC pin levels |
| `ch32/` | CH32V203C8T6 board layer (ch32fun) |
| `test/` | host build of the core for the golden comparison |
| `../tools/golden/` | PIC16 interpreter running `juke.asm`, carousel/keypad model, comparator |
| `../tests/corpus/` | scenarios with expected plays |

The older `jukebox.c` / `hal_rp2040.c` at the repo root came from the
RP2040 attempt. That port is **not** faithful to the asm (slot arithmetic,
keypad scancodes, slot counting and side polarity differ). Don't build on it.

## Build

    PATH=~/tools/xpack-riscv-none-elf-gcc/bin:$PATH make -C fw/ch32
    make -C fw/ch32 flash          # minichlink + WCH-LinkE

## Test

    tests/golden.sh [RANDOM_CASES]

This runs `juke.asm` and the C core on the same inputs and compares every
output (grid, segments, RUN/PLAY, lamps, alive) at every main-loop pass and
scan-lever poll. It also checks each scenario's expected `# plays:` list.
Timing in the scenarios is in ticks, two per loop (about 0.47 ms each).

Behaviour of the original that the scenarios have to respect:

- After a key is released, keys are ignored for 240 loops (about 0.22 s).
- After the third digit, a confirm window of about 2.3 s accepts only Reset.
- A wrong-side match costs a full revolution.

## Deliberate departures from juke.asm

- **Free play** (`juke_set_free_play`, `FREE_PLAY` in `ch32/board.h`; the
  owner's unit is free play only and the board has no coin input).
  Selections need no credit, and the credit digits stay blank. Entry starts
  on the first key press, so the record display shows now-playing whenever
  nobody is typing; the asm would sit at the "-" prompt for ever with
  credits fixed. A record finishing mid-entry doesn't wipe the digits being
  typed. Coin mode is unchanged and still golden-compared;
  `tests/corpus/free_play.scn` checks free play against expected plays (no
  asm reference exists for it).

- **Credits stop at 99.** In the asm, 100 or more credits shows junk in the
  tens digit, and 160 or more indexes past the segment table into erased
  flash, which effectively restarts the PIC.

## Timing

The PIC main loop measures 929-936 instruction cycles at Fosc 4 MHz (from
the UART setup: SPBRG 25, BRGH, 9600 Bd), so about 0.93 ms. `LOOP_US` in
`ch32/board.h` paces the CH32 to match, which keeps every loop-counted
constant unchanged: key hold-off, coin lockout, play pulse, confirm window.

## Bring-up checklist (not yet run on a chip)

1. Flash, then check that ALIVE (PC15) goes high and the five grids
   cycle at about 214 Hz (each grid on for 0.93 ms).
2. Check that RUN and PLAY stay low through reset (board pull-downs).
3. PA15, PB3 and PB4 are used as plain GPIO. Confirm that the V203 doesn't
   reserve them for debug out of reset (on the STM32F103 they are JTAG).
4. Set `IN_INVERT` in `ch32/board.h` once the input stage polarity is fixed.
5. With the scan lever held, RUN should follow HOME.

## Open

- Pin map is provisional until PCB layout.
- Mechanism voltage levels: to be measured / taken from the service manual.
- Wall boxes and coin switches: not supported (owner doesn't use them).
- Serial record selection (asm `getchar_poll`, disabled in 2017 because of
  line noise) is not ported. USART1 (PA9/PA10) and USB (PA11/PA12) are left free.
