# Jukebox controller board, rev A (CH32V203)

KiCad 10 project for the board that replaces the Rock-Ola Max II (model 481)
Mechanism Controller Logic Board #53560-A and takes over the Profit Setter's
displays, keyboard and lamps. The design notes, the traced #53560-A circuit
and the loom pinouts are in
[../docs/hardware-interface.md](../docs/hardware-interface.md). The firmware
pin map is [../fw/ch32/board.h](../fw/ch32/board.h).

![top](doc/top.png) ![bottom](doc/bottom.png)

- 150 mm wide x 127 mm high, 4 layers: F.Cu / B.Cu signals, In1.Cu GND plane, In2.Cu +9 V
  plane. **The outline is an ESTIMATE** of #53560-A, taken from the parts
  catalogue drawing. Check it with a ruler before ordering.
- P401 / P402 / P403 (KK-396 right-angle) are where #53560-A had them, so the
  mechanism looms plug straight in. The Profit Setter looms S705 (display),
  S701 (keyboard), S703 (lamps) and P704 (system) plug in along the top and
  right edges (KK-396 vertical); the owner extends them.
- Orientation is the true one, as the catalogue drawing reads with "LOGIC
  BOARD 53560-A" upright: P403 on the left edge (pin 10 at the top), P401
  then P402 along the bottom edge. The silk reads the right way up like this.
- CH32V203C8T6 on its internal oscillator. SWD, NRST and UART TX are on J1,
  a 6-pin WCH-LinkE header.
- All parts are on the top side. The connectors and J1 are hand-fit through-hole
  parts and are not in the JLC assembly files.

## How it is produced

| Step | Script | Writes |
|---|---|---|
| library | `gen_lib.py` | `lib/jukebox.kicad_sym`: box symbols for the 40xx CMOS and the NE556 |
| schematic | `gen_capture.py` (+ `tools/schgen.py`) | `jukebox*.kicad_sch`, four sheets (mcu, mech, disp, panel); **the netlist lives in gen_capture.py** |
| board | `build_pcb.py` (+ `placement.py`) | `jukebox.kicad_pcb`, unrouted |
| routing | `krt_route.sh` | KiCadRoutingTools: signals, repair, planes, repair; then `tools/clean_tracks.py`, corner chamfers, checks |
| orientation | `tools/rotate_board.py` | turns the routed board 90 degrees clockwise into its true, wide orientation (placement.py works in the page's portrait frame) |
| silk | `finish_pcb.py` | reference placement, loom names beside each connector, board label, zone fill |

```
make sch check     # schematic, ERC, netlist vs gen_capture.py
make layout        # place + route + silk (OVERWRITES jukebox.kicad_pcb)
make drc           # DRC + schematic parity + via-in-pad / sharp-corner checks
make fab           # build/fab: Gerbers, drill, JLC BOM (LCSC numbers) and CPL
make cost          # price the BOM from JLC's live parts library
```

These generators overwrite their outputs. Close KiCad before running them.
Once the schematic or board has been edited by hand, don't run them again.

## State on 2026-12-17

**Not ready to order**: the outline and the mounting holes are an estimate
(see "Before ordering"). Everything else is complete and checked:

- ERC 0; netlist check 0 problems (236 parts, 197 nets).
- DRC (all severities, refilled and as saved): **0 violations, 0 unconnected,
  0 schematic parity issues**. 0 vias on pads; 0 visible sharp corners
  (28 corners sit under a via or pad). GND, +9 V and +3V3 each fill as a
  single piece of copper.
- Track audit: 4 detours (OUTEN_B, NPLAY, LO_ERR, STOP_B: up to 3x the
  direct distance, all slow logic), 21 short zigzags, 35 two-pad nets with
  2-6 vias (the CH32 fan-out: KB2/KB3/VFD_C/VFD_D take the most), 89 track
  segments under SOIC/LQFP bodies (no solder there, so harmless).
- About 170 mm of slow signals (mostly KB3/KB4/KB8) run on the plane layers
  In1/In2. They cut slots in the planes but don't split them.
- Silk: 31 crowded references are hidden (R38, R40-R42, R93/R94/R98, some
  driver cells, a few decoupling caps). The CPL and BOM still carry them.
  Jumper and test-point refs (JP1-JP4, TP1) are placed first so they always show.
- Signal tracks are 0.15 mm wide with 0.15 mm space (Default netclass); power
  is 0.3-0.6 mm. The largest potential difference on the board is 30 V
  (+9 V against -21 V); IPC-2221B B2 asks 0.1 mm for that.

### How the routing was finished (2026-12-16/17)

`make layout` alone does **not** reproduce this board. After `krt_route.sh`
(4 runs; the last left 7 connections open around U2), these steps followed,
each graded with `tools/grade.sh`:

1. Removed the F.Cu keep-out under U2's body. It left no room for the VSS/VDD
   pin stubs and plane vias inside the pad ring, and B.Cu already ran under
   the body.
2. Plane weld (GND/+9V/+3V3, KRT improvement gate off) plus a signal repair
   pass: 0 open.
3. OPTO_SUP stripped and re-routed (a 0.105 mm clearance to a VMAINS via).
4. FIL_A (S705-1 to P704-11, 0.6 mm) replaced by three straight segments
   (`tools/replace_net_route.py`). The router had left 600 fragments.
5. +3V3 stripped and re-routed at 0.4 mm. The weld had drawn 1.6-2.0 mm
   tracks, including a hook round J1.
6. clean_tracks + chamfer passes; LAMP_PLAY_IN and Q405_B (which those passes
   broke) re-routed; Q405_B's T-junction redrawn with 45 degree bends.
7. (2026-12-17) Whole board turned 90 degrees clockwise with
   `tools/rotate_board.py` (rigid: DRC unchanged, every CPL rotation moved by
   exactly -90) and the silk laid out again with `finish_pcb.py`. The
   board had been drawn from the catalogue page as printed, which is the
   #53560-A turned on its side. **Coordinates in steps 1-6 and in
   placement.py are in the old portrait frame**: new (x, y) =
   (100 + 150 - (old y - 100), 100 + (old x - 100)).

So **never re-run `make layout` or `finish_pcb.py` over this board** once
someone has edited it in KiCad.

## JLC package

`fab/` holds the upload set (regenerate with `make fab`): `jukebox-gerbers.zip`
(F.Cu, In1.Cu, In2.Cu, B.Cu, mask, paste, silk, edge, drills),
`jukebox-bom.csv` and `jukebox-cpl.csv` (216 SMD placements, all on the top
side; fiducials, solder jumpers, connectors and J1 are left out).

- Order as 4 layers, 1.6 mm, stack-up JLC04161H-7628, HASL or ENIG.
- Parts are about $31.58 for 5 boards, plus $36 of Extended-part loading fees
  (12 Extended lines: the CH32, the CMOS ICs, NE556, LTV-814S, the trimmer,
  MMBT3906, and the 1206/2512 resistors). All parts were in stock on
  2026-12-16.
- **Hand-fit after delivery** (not in the BOM): J2 P401 (12-way), J3 P402
  (6-way), J4 P403 (10-way) KK-396 right-angle headers (Molex 26-60-5xxx
  family); J5 S705 (14), J6 S703 (8), J7 S701 (8), J8 P704 (12) KK-396
  vertical headers (Molex 26-60-4xxx family); J1 6-pin 2.54 mm header.
- Check JLC's CPL preview for the rotation of the SOT-23s, SOT-223, SMDIP-4
  (U8), LQFP-48 and the SOICs before confirming.

## Before ordering

- **Outline and holes**: measure the old #53560-A (outline, the four hole
  centres, and the P401/P402/P403 pin-1 positions) and correct `placement.py`
  / `build_pcb.py`. If anything moves, the board has to be re-routed and
  re-finished.
- **Loom housings**: check that the old P401-P403 and Profit Setter housings
  fit KK-396 (0.156 in) headers.
- **S705 pins 2/7**: ohms check S705-1 to 2 and 1 to 7 on the display loom,
  then set JP3/JP4 (filament vs F segment; see docs/hardware-interface.md).
- **JP1 / JP2** (P402-6 to P401-7, A-B to P401-3) are bridged by default.
  Buzz them out on the old board and cut the bridge if the link isn't there.
- **TP1** (P403-3, home switch N.O.): where it went on #53560-A is unknown.
  It is brought out to TP1 only.
- Firmware bring-up items (grid order, keyboard order, input polarity,
  AUDIO_LEVEL) are in [../fw/README.md](../fw/README.md). They are all
  `board.h` table edits and need no board change.
