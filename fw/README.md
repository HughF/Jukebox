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

## Pin map

`ch32/board.h` matches the PCB netlist (`hw/gen_capture.py`). Every board
stage is non-inverting as the CH32 sees it: GPIO high puts +9 V on that VFD
line or lamp and drives that mechanism signal high. Inputs come through a
CD4050 and carry the levels the old IC401 socket saw. `jukebox.c` converts
to the PIC pin levels that `juke_core` works in.

| Function | Pins |
|----------|------|
| VFD segments a-g | PD0 PD1 PC15 PA0 PA1 PC13 PC14 (PD0/PD1 = OSC pins, remapped to GPIO; no crystal) |
| VFD grids (S705-14/12/13/10/11) | PA6 PA4 PA5 PA2 PA3 |
| Keyboard S701-2..8 | PB3-PB9 (columns driven high, rows pulled down inside the chip) |
| Mechanism in: side, encoder, home, scan, play | PA7 PB0 PB1 PB10 PB11 |
| Mechanism out: RUN, STOP/play, OUTEN, AUDIO | PB12 PB13 PB14 PB15 |
| Lamps: error, selection, playing, coins, bonus | PA8 PA10 PA11 PA12 PA15 |
| ALIVE LED, UART TX | PB2, PA9 |
| SWD | PA13/PA14 on the 6-pin WCH-LinkE header |

JTAG is disabled (SWD only) so that PA15/PB3/PB4 are free as GPIO.

## Bring-up checklist (not yet run on a chip)

1. Without the looms connected, flash it and check that the ALIVE LED
   flashes and the five grid lines (S705-10..14) cycle between -21 V and
   +9 V, each high for about 0.93 ms.
2. Check that RUN, STOP and OUTEN stay low through reset and while NRST
   is held (100k base pull-downs on the board).
3. **Grid order**: enter a selection. If the digits come out in the wrong
   place, swap the `GRID_FOR_BITn` entries.
4. **Keyboard**: press each key. If keys come out wrong, fix the
   `COL_FOR_BITn` / `ROW_KBDn` entries (the S701 loom order is assumed 1:1).
5. **Input polarity**: with the mechanism at home, HOME should read low. As
   the carousel steps, the encoder should pulse low once per slot. Set a bit
   in `IN_INVERT` for each input that comes out inverted.
6. **AUDIO_LEVEL**: measure P704-9 on the old Profit Setter while a record
   plays and while idle, then set `AUDIO_LEVEL` to the playing level.
7. With the scan lever held, RUN should follow HOME.

## Open

- Mechanism voltage levels are taken from the traced #53560-A, not yet
  measured.
- Wall boxes and coin switches: not supported (the owner doesn't use them).
- Serial record selection (asm `getchar_poll`, disabled in 2017 because of
  line noise) is not ported. USART1 TX (PA9) is on the programming header
  for debug only.
