# Rock-Ola Max II (model 481): interface notes for the replacement board

Source: `docs/service-manual/schematic/Rock-Ola_481_Wiring-Diagramm-2.pdf`
(control system sheet), read 2026-12-16. Sheet 1 is the amplifier.

## What the 2017 PIC board replaced

The 2017 PIC board was someone else's build. Only its code (`juke.asm`) and
notes (`PicHardware.md`, `MechanismControl.md`) survive; there is no board,
photo or schematic of it. The interface below is designed from the Rock-Ola
schematic, not copied from the 2017 hardware.

The **Profit Setter / Credit Unit, PCB #53355-A** (credit-controller MPU
IC703, credit ROM IC702, display controller IC701, lamp shift register
IC705, keyboard lines K1-K4). The new board takes its place.

Its connectors:

| Conn | Housing | Goes to |
|------|---------|---------|
| P700 | 12-way | system cable: logic ground, data clock, data line, data out, **9.6 V DC**, scan enable, **-21 V DC**, audio control, **2.4 V AC** x2 |
| S705 | 14-way post, green 49292-05 | selection & display cable #53767-A → record display + credit display |
| S702 | 10-way post, white 49291 | coin switches (ADD 1/2/5/10 on K1/K2, D1/D2) |
| S701 | 8-way post, red 49290-02 | keyboard assembly |
| S703 | 8-way post, blue 49290-06 | lamps / display-board LEDs |

The original credit unit talks to the mechanism over a clocked serial bus
(DATA CLOCK / DATA LINE / DATA OUT / SCAN ENABLE). The 2017 board did not
use that bus; it wired straight to the mechanism MCU socket (below).

## Mechanism side: IC401 on Mechanism Controller Logic Board #53560-A

IC401 is the mechanism MCU, 28-pin, **+9 V on pin 15, ground on pin 21**.
Everything around it is 4000-series CMOS on +9 V. The pins the 2017 board used:

| IC401 pin | Schematic name | 2017 notes said | PIC pin | Board direction |
|-----------|----------------|-----------------|---------|-----------------|
| 1  | A-B           | side         | RC0 SIDE    | input  (IC405 buffer drives it) |
| 3  | HOME SWITCH   | carousel status | RC2 HOME | input  (IC404 inverter) |
| 4  | ENCODER       | encoder      | RC1 ENCODER | input  (IC402 556 one-shot) |
| 26 | SCAN          | home         | RC3 SCAN    | input  (IC404 inverter) |
| 20 | RUN           | run          | RD0 RUN     | output (into IC408 NAND → Q405) |
| 19 | STOP          | play trigger | RD1 "STOP"  | output (into IC407 AND) |

`MechanismControl.md` swaps pins 3 and 26; the schematic wins. The PIC
code's names (RC2 = HOME, RC3 = SCAN) agree with the schematic.

Levels are **0 / 9 V CMOS** with common logic ground, so no isolation:

- Inputs: divider to 3.3 V (e.g. 10 k / 4.7 k → 2.9 V from 9 V).
- Outputs: 3.3 V cannot reach a 9 V CMOS V_IH (~6.3 V). Use an N-FET or NPN
  with a pull-up to IC401's +9 V (pin 15). This inverts; `board.h` will get
  an output-invert mask.
- Still to confirm with a meter or by tracing the gates: the active level
  of RUN and STOP at the socket, and whether the PIC's polarity matched it
  directly or through its "inverting logic" stage.

## Displays: vacuum fluorescent, not LED

- Record Display PCB #52030-A: 3-digit VFD DD901, FIL on display pins
  1/17, GRID #1-#3, segments A-G. Also "Record Playing" (LED #13) and
  "Your Selection" (LED #12) via 330 R.
- Credit Display PCB #52035-A: 2-digit VFD DD801, FIL 1/17, two grids,
  segments A-G. Also "Add More Coins" (LED #11) and "Reset & Reselect"
  (LED #10) via 330 R.
- Supplies: filament 2.4 V AC centre-tapped from display filament
  transformer T2; -21 V DC from the regulator board (Q203/Q204, 22 V zener);
  +9.6 V from an LM317.
- The original driver IC701 has a pin on -21 V and drives each line through
  1 k with 470 pF to ground. That is the usual PMOS VFD drive: lit ≈ +9 V,
  off pulled toward -21 V.

**Implication:** a ULN2803 (sinks only to 0 V) can't fully cut off a
grid or segment if the filament sits near -21 V, which would give ghosting.
Proposed drive: high-side source drivers (UDN2981/TD62783 class, 8 ch)
switching +9.6 V, with pull-downs to -21 V on all 12 lines (7 segments +
5 grids). Logic inputs come straight from the CH32. To check: where the T2
centre tap is tied (the regulator board side of the sheet), and what the
2017 board's pull-ups went to (unknowable: board not available).

## Keyboard

The keyboard switches sit on the display grid lines (columns) and are read
back on three rows. This matches `juke.asm` getkey (4 columns x 3 rows).
The credit unit's K1-K4 lines also carry the coin switches via diodes
CR735-741.
