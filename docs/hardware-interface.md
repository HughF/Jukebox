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

## Scope v2 (owner, 2026-12-16): one new board replaces three

The owner's unit is a Max II on **free play**. Plan:

- **New board replaces the Mechanism Controller Logic Board #53560-A**:
  same location, outline and P401/P402/P403 connectors, so the mechanism
  wiring and the Mech Power board are untouched.
- **Profit Setter #53355-A removed** (unreliable). Its jobs move onto the
  new board: keyboard (S701 loom), VFD record and credit displays plus
  their LEDs (S705 loom), lamps (S703). Credits are only needed if free
  play is turned off.
- **Hit Tracker #53365-A removed.** Popularity meter (MM5799 + 2x 74C930
  RAM + MM5785 + 5-digit VFD), listen-only on the clock/data/wall-box bus;
  nothing else depends on it.
- **Battery board #52255-A** only kept the old MPUs' RAM alive; the CH32
  keeps settings in flash, so it can go.

### What the new board must recreate from #53560-A

| Function | Original | Notes |
|----------|----------|-------|
| Mechanism MCU | IC401 MM5799NAX (PMOS COPS, +9 V) | CH32V203 |
| HOME input | home microswitch (Mech Cable #3) → IC404 → pin 3 | switch to ground; debounce |
| A-B input | A-B microswitch → IC405 → pin 1 | |
| ENCODER | opto interrupter #52250-A (Q501 output) → 556 one-shot IC402 → pin 4 | one-shot can move into firmware |
| SCAN | service scan switch #52664-A → IC404 → pin 26 | |
| RUN | pin 20 → IC408 → Q405 → Mech Power board | |
| STOP | pin 19 → IC407 gating → Q406 → P402 | |
| Power fail, clear, test/load memory, 160 strap, music/index LEDs, reed relay K401, money counter, wall box | rest of #53560-A | each to be traced: keep, simplify or drop |

Mech Power board #52245-A (dual-coil latch relay K301, reverse relay K302,
Darlington stage, delay module) plus cam switches #1/#2/#2A sequence the
magazine and gripper motors. The logic board only starts the carousel and
triggers the play cycle, so the power board stays as-is.

### Still to trace before schematic capture

1. Every pin of P401 (12), P402 (6), P403 (10) on #53560-A: name, level,
   and which circuit drives or reads it.
2. The drive circuits into P302 on the Mech Power board (Q305/Q306 bases via
   1.5 k: what voltage and current the new board must source).
3. Where the T2 filament centre tap is referenced (VFD cut-off bias).

### #53560-A outline (from parts catalogue p.30 drawing; ESTIMATE, confirm with a ruler)

Scaled off IC401's 0.1" DIP pitch (~188 px/in at 150 dpi render); the
0.156" header pitch cross-checks, so the drawing looks close to 1:1.

- Board ~5.9" wide x 5.0" high (~150 x 127 mm). The catalogue page prints the
  drawing on its side; turned so "LOGIC BOARD 53560-A" reads upright, P403 is on
  the left edge (pin 10 at the top) and P401 then P402 run along the bottom edge.
  The edge names below are as the page is printed (right = bottom, bottom = left).
- 4 mounting holes near the corners, centres ~5.4" x 4.3" apart (~137 x 109 mm).
- Headers: right-angle 0.156" posts (Molex 49288 contacts in the cable callouts).
- Left edge: SW-1 (slide), SW-2, SW-3 (key switches: test / load memory /
  clear), LEDs #4 9.6 V, #5 timer, #6 index, #7 music.

Wire colours at the board (drawing, pin 1 first):

| Conn | Pins (1 → n) |
|------|--------------|
| P402 (6, right edge, top) | GRN-WHT, RED-BLK, YEL-BLK, BLU-YEL, BLK, PUR-WHT |
| P401 (12, right edge) | PINK, BLK-WHT, —, BLU, GRY-WHT, GRY-BLK, —, TAN-BLK, ORN, TAN, PUR, ORN-BLU |
| P403 (10, bottom edge, pin 10 at left) | 1 —, 2 WHT-BLU, 3 ORN-RED, 4 BRN, 5 WHT-ORN, 6 YEL-RED, 7 TAN-GRN, 8 BLK-WHT, 9 PINK, 10 PUR-WHT |

P403 functions (cross-checked against Mech Cable #3 #52491-A, both ends):

| P403 | Colour | Goes to |
|------|--------|---------|
| 2 | WHT-BLU | service scan switch #52664-A pin 4 |
| 3 | ORN-RED | home switch N.O. contact (marked RUN) |
| 4 | BRN | A-B switch N.C. → A-B input (47 k pull-up R436, 10 k/10 nF, IC405 → IC401 pin 1) |
| 5 | WHT-ORN | service scan switch pin 5 |
| 6 | YEL-RED | opto interrupter #52250-A P501-3 (opto output → R411 → Q401 base) |
| 7 | TAN-GRN | opto P501-5, fed from VMAINS through R401 4.7 k (LED) |
| 8 | BLK-WHT | common: switch commons, opto ground |
| 9 | PINK | opto P501-4: +9.6 V opto supply (corrected 2026-12-16; earlier read as the output) |
| 10 | PUR-WHT | home switch N.C. contact (HOME) → R434 47 k pull-up, 100 k/10 nF, 74C14, 4069 → IC401 pin 3 |

P402 ↔ Mech Power P302 (via Mech Cable #2): 1 GRN-WHT → P302-4 (Q406 STOP
driver collector), 2 RED-BLK → P302-6 (index LED #6), 3 YEL-BLK → P302-7
(music LED #7), 4 BLU-YEL → P302-1 (K401 reed relay coil via 820 R),
5 BLK → P302-8 (common), 6 PUR-WHT → P302-5.

P401-6 START MECH (GRY-BLK, Q405 collector via 2.7 k) leaves on the 15-way
system cable at P-5, towards the regulator board's play relay. The circuit
is kept as-is, so its far end needs no further tracing.

Power-fail detector: dropped. It only let IC401 save state to battery RAM.
Filament centre-tap bias: made on the regulator board (kept), so the new
board only reproduces MM57163 output levels (~+9 V on, pulled to -21 V off).

**Owner 2026-12-16: Mech Power board #52245-A stays.** The new board is a
complete replacement for #53560-A, not a socket adapter.

Cross-references: P402 ↔ Mech Cable #2 (S402) → Mech Power board P302;
P403 ↔ Mech Cable #3 (home / A-B switches, opto interrupter, scan switch);
P401 ↔ system / main mech cable (9.6 V, logic common, data bus, start mech,
money counter, wall box, battery).

### Owner decisions (2026-12-16)

- New board goes where #53560-A sits, with P401/P402/P403 in the same
  places. The owner will extend the Profit Setter looms (S701/S703/S705) to
  reach it as required.
- **Free play only**: no coin input. **No wall box** support.

## Board architecture (decided 2026-12-16)

The gating between IC401's pins and the Mech Power board (IC407 AND chain
into STOP/Q406, IC408 NAND with HOME into RUN/Q405, Schmitt + RC input
conditioning, the 556 encoder one-shot) is real combinational logic, and
its polarity can't be fully verified from a scan. So:

**Keep #53560-A's glue circuitry unchanged and replace only IC401
(MM5799) with the CH32, level-shifted at IC401's pin functions.** The 2017
board proved that driving those pin functions with juke.asm works, so the
glue stays correct by construction and juke_core's pin-level HAL maps
straight on.

| Block | Keep / drop | Notes |
|-------|-------------|-------|
| Input conditioning (47 k pull-ups to 9 V, RC, 74C14/4069) for HOME, A-B, SCAN, PLAY | keep | |
| Encoder: opto → Q401 → 556 one-shot IC402 → pin 4 | keep | |
| RUN gating IC408 + Q405 driver | keep | |
| STOP gating IC407 + Q406 driver → P402-1 | keep | |
| K401 reed relay, music/index LEDs (P402) | keep | driven as on #53560-A |
| IC401 MM5799 | **replace** | CH32V203 |
| 9 V → 3.3 V (pins 1, 2, 3, 4, 26 + FUNCTION IN, CLEAR) | new | CD4050 at VDD = 3.3 V (inputs tolerate up to 18 V) |
| 3.3 V → 9 V (RUN 20, STOP 19, spare) | new | CD40109 or NPN + pull-up |
| IC403 tri-state bus buffer, data clock/line/enable, scan enable | drop | Profit Setter and Hit Tracker removed |
| 360 kHz resonator oscillator | drop | |
| Wall box in, money counter | drop | owner: no wall box, no coins |
| Battery power (P401-12) | drop | CH32 keeps settings in flash |
| Power-fail detector | review | CH32 brown-out reset may cover it |
| Test / load memory / 160 strap / clear switch matrix | drop or map to CH32 GPIO | asm doesn't use them |

P401 pins: 1 9.6 V DC, 2 logic common, 3 —, 4 money counter, 5 scan enable,
6 START MECH, 7 —, 8 wall box in, 9 data clock out, 10 oscillator out,
11 data line, 12 battery power.

Added from the Profit Setter (S701/S703/S705 headers; owner extends looms):
VFD drive (12 lines, source drivers + pull-downs to -21 V), keyboard rows,
display-board LEDs and lamps.

### Open before capture

1. ~~Keyboard~~ resolved, see "Keyboard assembly #52425-A" below.
2. Where START MECH (P401-6) lands on the Mech Power board, to confirm
   Q405's collector is that line.
3. Power-fail detector: keep, or rely on CH32 BOR.

## Keyboard assembly #52425-A (traced 2026-12-16)

4 x 3 matrix, one series diode per key (CR601-CR611), connector P601 (8-way
0.156", pin 1 unused). Diodes conduct column → row.

| P601 pin | Side | Keys | juke.asm |
|----------|------|------|----------|
| 4 | diode (column) | 0, 1, 2 | column 0 (GRID2) |
| 3 | diode (column) | 3, 4 | column 1 (GRID4 bit) |
| 7 | diode (column) | 5, 6, 7 | column 2 (GRID3 bit) |
| 8 | diode (column) | 8, 9, Reset | column 3 (GRID5) |
| 5 | switch (row) | 0, 3, 5, 8 | KBD1 |
| 6 | switch (row) | 1, 4, 6, 9 | KBD2 |
| 2 | switch (row) | 2, 7, Reset | KBD3 |

This is exactly the asm's keys table, so juke.asm was written for this
keyboard. New board: the keyboard gets its own 3.3 V column outputs, driven
high in step with the grid scan (the board HAL mirrors the active grid
bit), and rows are read high through pull-downs. The HAL inverts both, so
juke_core still sees the PIC's levels (column low = active, row low =
pressed). The keyboard never sees VFD voltages.

## #53560-A glue netlist, as kept on the new board (traced 2026-12-16)

Rails: P401-1 +9.6 V → D412 → **+9 V** logic (C434 100 uF); +9.6 V → D403 →
**+9 V MAINS** (encoder stage, 556, LEDs). The CMOS logic runs on +9 V.

Inputs (each pull-up is to +9 V):

| Signal | Connector | Conditioning | To |
|--------|-----------|--------------|----|
| HOME | P403-10 PUR-WHT (home sw N.C.) | R434 47 k up, R435 100 k + C424 10 nF, IC406 74C14 (5→6) | IC404 4069 (3→4) = IC401 pin 3 level; IC406-6 also → IC407-8 |
| A-B | P403-4 BRN | R436 47 k up, R427 10 k + C421 10 nF, IC405 4050 (5→4) | IC401 pin 1 level |
| SCAN | P403-2 WHT-BLU (service sw) | R432 47 k up, R433 10 k + C422 10 nF, IC406 (3→4) | IC407 (1,2→3) with SCAN ENABLE, IC404 (9→8) = IC401 pin 26 level |
| SCAN ENABLE | P401-5 GRY-WHT | R442 1 k up, R443 10 k + C429 | IC407-1. Profit Setter removed: stays high |
| PLAY | P403-5 WHT-ORN (service sw) | R428 47 k up, R429 10 k + C423 10 nF; SW-1 (+R430 47 k) can ground it; IC406 (9→8) | IC401 pin 2 level; IC404 (5→6) = ¬PLAY → IC407-6 |
| ENCODER | opto via P403-6/7/9 | Q401 + R401/R402/R403/R411/R412, C401/C402, D401/D404, 556 IC402 one-shot (R404/R410 trim/C404) | IC401 pin 4 level; timer LED #5 |

Outputs:

| Signal | Gating | Driver | Connector |
|--------|--------|--------|-----------|
| RUN (IC401 pin 20) | IC408 (8,9→10) = ¬RUN; IC408 (5,6→4) = NAND(¬RUN, HOME level) | R448 10 k + C433 → Q405 MPS-A06, collector R441 2.7 k | P401-6 START MECH |
| STOP (IC401 pin 19) | IC407: (STOP · ¬PLAY) · IC406-6 (HOME) · POWER FAIL | C432, R447 10 k → Q406 MPS-A06, collector R452 2.7 k | P402-1 → Mech Power P302-4 |

New board: **IC407-13 (was POWER FAIL) is driven by a CH32 "outputs
enable" GPIO, pulled low**, so STOP can't fire while the CH32 boots or is
held in reset.

P402 passive loads: K401 reed relay coil R452 820 R 1/2 W + D413 + C435
from P402-4; music LED #7 R450 1.5 k from P402-3; index LED #6 R451 1.5 k
from P402-2; common P402-5. D413's orientation puts P402-2/3/4 positive
relative to the common. Every #53560-A resistor is 1/4 W except R452
(1/2 W), so the P402 drive is at most about 21 V.

K401's contacts (pins 1-4) pull the filtered PLAY node (the R429/R430/C423
junction) to GND. The new board replaces K401 with an AC-input LTV-814S
opto (U8, 2.2 k 2512 series) whose transistor does the same job, so the
coil drive can be 9-21 V AC or DC.

Q401's emitter return (D404/R412/C402) goes to local GND.

**556 encoder stage (IC402, U9 on the new board).** Timer 1 is a one-shot
triggered through C401 (27 nF, 22 nF on the new board), R403 33 k and D401
from the Q401 collector (R402 10 k pull-up). It times on R404 2.2 k + R410
50 k trim and C404 0.47 uF, with C403 on CV1. OUT1 → C407 → TRIG2 (R405
33 k, D402). Timer 2 is R406 100 k / C405 0.1 uF (about 11 ms), with C406
on CV2. OUT2 = ENCODER, plus timer LED #5 through R408 560 R. RESET (pins
4/10) had R407 10 k to GND and D415 from power-good; on the new board it
is OUTEN. D411 (battery backup into +9 V) is dropped.

Dropped with IC401: IC401's reset/watchdog (FUNCTION IN pin 8, CLEAR pin 11,
IC408 1-3/11-13, Q402/Q404, C415/C416, clear switch), test / load memory /
160-strap matrix, oscillator, IC403 bus, power-fail detector, money counter,
wall box, battery.

**For the owner to buzz out on the old #53560-A (continuity meter):**

1. P402-6 (PUR-WHT) ↔ P401-7? (it looks like a straight pass-through).
   JP1 on the new board makes this link; it is bridged by default.
2. P403-4 (A-B, BRN) ↔ P401-3? (the A-B node also runs towards P401).
   JP2, bridged by default.
3. ~~K401 reed relay contacts~~: resolved from the scan (see above).
4. P403-3 (home N.O., ORN-RED): its destination on #53560-A is unknown.
   The new board brings it to TP1 only.

## Display loom S705 (selection & display cable #53767-A, traced 2026-12-16)

The new board's display header must match the Profit Setter's P705 (14-way
0.156" post) pin for pin, so the existing loom plugs straight in.

| S705 | Colour | Function | Record display #52030-A (Duo-Tyne → DD901 pin) | Credit display #52035-A |
|------|--------|----------|-----------------------------------------------|-------------------------|
| 1 | YEL-RED | filament | DT15 → 17 | DT15 |
| 2 | YEL | seg F | DT4 → 4 | yes |
| 3 | WHT-RED-BLU | seg G | DT6 → 5 | yes |
| 4 | WHT-BLK-BLU | seg C | DT9 → 9 | yes |
| 5 | WHT-BLK-ORN | seg A | DT14 → 16 | yes |
| 6 | WHT-BLK-GRN | seg B | DT12 → 14 | yes |
| 7 | WHT-RED-GRN | filament | DT5 → 1 | yes |
| 8 | WHT-BLK-YEL | seg D | DT8 → 8 | yes |
| 9 | WHT-RED-ORN | seg E | DT7 → 7 | yes |
| 10 | TAN-RED | credit grid (#4 or #5) | — | yes |
| 11 | GRN-ORN | credit grid (#4 or #5) | — | yes |
| 12 | ORN-RED | GRID #2 | DT11 → 12 | — |
| 13 | ORN-WHT | GRID #3 | DT10 → 10 | — |
| 14 | ORN-BLK | GRID #1 | DT13 → 15 | — |

7 segments bussed to both displays + 5 grids + 2 filament = 14. The
filament (2.4 V AC) passes through from the system connector (Profit
Setter P704), so the new board carries it from its P704-equivalent to S705
pins 1 and 7.

Record display Duo-Tyne 1-3 carry the "Your Selection" (LED #12) and
"Record Playing" (LED #13) LEDs and their common (330 R + diode each, on
the display board). They arrive via the lamp loom S703 (PINK / PUR-GRN /
BRN-BLU), as do the credit display's "Add More Coins" (#11) and
"Reset & Reselect" (#10) LEDs.

Digit order: the record display's left/middle/right digit and the credit
display's tens/units are not certain from the drawing. `board.h` will map
juke_core's five digit positions to the five grid lines through a table, so
any mismatch is a one-line firmware fix. (The credit digits are blank in
free play anyway.)

**S705 pins 2 / 7 conflict.** The Profit Setter sheet (P705 box, read
1, 2, 7, 3, 9, 8, 4, 12, 10, 13, 11, 6, 14, 5 from the top) puts the two
2.4 V AC filament rails on pins **1 and 2**, and IC701-18 via R708 1 k on
pin 7. The loom drawing above puts the filament on **1 and 7** (DD901 pins
17 and 1, a VFD's end pins) and seg F on 2. The new board brings S705 pins 2
and 7 through solder jumpers so either reading can be selected. Default:
the loom drawing (2 = seg F, 7 = filament). **Owner check:** with the loom
unplugged from the old Profit Setter, measure ohms across S705 1-2 and
1-7 at the display end: the filament pair reads a few ohms.

## Lamp loom S703 (Profit Setter P703, traced 2026-12-16)

On the Profit Setter, P703 is driven by shift register IC705 (CMOS, +9 V),
each line through 100 R. The LEDs (330 R + diode each) sit on the display
boards.

| P703 | Profit Setter source | Lamp | juke.asm bit (lit = low) |
|------|----------------------|------|--------------------------|
| 1 | IC705-13 via R746 100 R | "ERROR" = Reset & Reselect LED #10 | RD4 (press reset) |
| 4 | IC705-12 via R745 100 R | YOUR SELECTION LED #12 | RD5 (digit entry) |
| 5 | IC705-11 via R744 100 R | RECORD PLAYING LED #13 | RD6 (now playing) |
| 6 | IC705-2 via R743 100 R | ADD MORE COINS LED #11 | RD7 (no credit) |
| 7 | IC705-3 via R742 100 R | BONUS LIGHTS ENABLE | not in juke.asm: spare output, default off |
| 2, 3, 8 | not connected on the Profit Setter | | |

Polarity: on the Profit Setter a lamp line is lit when high (sourcing from
+9 V). juke.asm drives its lamp bits lit when low. The new board's lamp
driver is a 9 V source driver, and `board.h` inverts.

**Free play:** juke.asm would hold ADD MORE COINS lit forever (credits are
always 0). juke_core now suppresses it in free play, and
`tools/golden/compare.py` checks that it never lights (mutation-tested).

## System connector P704 (Profit Setter, traced 2026-12-16)

12-way, from the regulator board via the system cable.

| P704 | Signal | New board |
|------|--------|-----------|
| 1 | LOGIC GROUND | GND |
| 3 | +9.6 V DC | not used (logic +9.6 V comes in on P401-1) |
| 4 | −21 V DC | VFD off-bias rail |
| 5 | DATA LINE | not connected (Hit Tracker removed) |
| 6 | DATA OUT | not connected |
| 7 | DATA CLOCK | not connected |
| 9 | AUDIO CONTROL | 9 V CMOS output through 1 k, CH32 controlled |
| 10 | SCAN ENABLE | not connected; tied high on board (P401-5 node) |
| 11, 12 | 2.4 V AC (filament) | to S705 filament pins |
| 2, 8 | not connected | |

**AUDIO CONTROL** leaves the Profit Setter through IC704 (inverting tri-state
buffer from MM57163 IC701-12) and R735 1 k. On the regulator sheet it runs
as BRN-WHT past play-relay contact K1-2 to the amplifier cable, towards the
muting & squelch board #52345-A. Its idle and playing levels can't be read
off the scan, so the new board drives it from a CH32 GPIO through a 9 V
level shifter and 1 k, with the level set by `board.h`. **Owner check:** with
the old Profit Setter in, measure P704-9 to ground while a record plays and
while idle.

## New board as built (hw/, 2026-12-16)

One 4-layer board, 150 mm wide x 127 mm high (ESTIMATE of the #53560-A
outline; the owner will confirm with a ruler). P401/P402/P403 are in the old
positions: P403 on the left edge, P401 and P402 along the bottom. The Profit
Setter's P704/S705 looms plug in along the top edge, S701/S703 along the right. Stack-up: In1 GND plane, In2 +9 V plane, signals on F/B.

| Block | Parts |
|-------|-------|
| Supply | +9.6 V (P401-1) → D1 → +9 V, D2 → VMAINS (as D412/D403); AMS1117-3.3 → +3V3 for the CH32 |
| MCU | CH32V203C8T6, HSI only, 6-pin WCH-LinkE header (SWD + UART TX) |
| 9 V → 3.3 V inputs | CD4050 at 3.3 V (U3) |
| 3.3 V → 9 V outputs | NPN + 10 k pull-up, re-inverted by spare 4069 gates where needed; 100 k base pull-downs keep every output safe in reset |
| #53560-A glue (kept as traced) | 40106, 4069, 4081, 4011, NE556, MMBTA06 drivers, LTV-814S in place of K401 |
| VFD (S705) | 12 discrete high sides: GPIO → 4.7 k → MMBT3904 → 4.7 k → MMBT3906 (10 k B-E), collector to the line with 22 k to -21 V. Lit = +9 V |
| Lamps (S703) | 5 of the same high sides through 100 R |
| Keyboard (S701) | CH32 columns/rows direct, 1 k series |
| AUDIO CONTROL (P704-9) | 9 V shifter + 1 k |

S705 pins 2 and 7 (the filament conflict, see above) are selected by the
3-pad jumpers JP3/JP4 between the VFD F line and filament B. Check S705
pins 1-2 and 1-7 with an ohmmeter before setting them.
