"""Footprint placement: ref -> (x, y, rot[, side]) in KiCad mm (y down).

Board = #53560-A outline ESTIMATE, 127 x 150 mm (docs/hardware-interface.md,
scaled off the parts-catalogue drawing p.30; the owner will confirm it).
Coordinates below are from the board's top-left corner, as the catalogue
drawing is printed on the page (component side). That is the board turned
90 degrees anticlockwise: tools/rotate_board.py turns the routed board
clockwise into its true, wide orientation (150 x 127 mm) before the silk
is laid out, so the edges named here become: right -> bottom,
bottom -> left, left -> top, top -> right.

  right edge   P402 (J3, pin 1 at y 33.7) and P401 (J2, pin 1 at y 72.2),
               right-angle KK-396, mating face at the edge, as #53560-A
  bottom edge  P403 (J4), pin 10 leftmost at x 43.4, right-angle
  left edge    S705 display loom (J5) and P704 system connector (J8), vertical
  top edge     S701 keyboard (J7) and S703 lamps (J6), vertical
  holes        ~109 x 137 mm apart (drawing)

Blocks: VFD drivers beside S705; lamp drivers under S703; MCU centre;
mechanism glue bottom-right near P401/P402/P403; encoder stage bottom-left.
"""
X0, Y0 = 100.0, 100.0
W, H = 127.0, 150.0
P = {}


def at(ref, x, y, rot=0, side='F'):
    P[ref] = (round(X0 + x, 3), round(Y0 + y, 3), rot, side)


# ---------------------------------------------------------------- connectors
KK_FRONT = 9.26           # pad row to mating face of the right-angle KK-396
at('J3', W - KK_FRONT - 0.3, 33.7, 270)        # P402, pins downwards
at('J2', W - KK_FRONT - 0.3, 72.2, 270)        # P401
at('J4', 79.0, H - KK_FRONT - 0.3, 180)        # P403, pin 1 right, pin 10 left
at('J5', 6.6, 16.0, 270)                       # S705 (14), pins downwards
at('J8', 6.6, 82.0, 270)                       # P704 (12)
at('J7', 16.0, 6.6, 0)                         # S701 (8), pins rightwards
at('J6', 58.0, 6.6, 0)                         # S703 (8)
for r, (x, y) in zip(('H1', 'H2', 'H3', 'H4'), ((7.5, 5.5), (116.5, 5.5), (7.5, 142.0), (116.5, 142.0))):
    at(r, x, y)
at('FID1', 14.0, 141.0)
at('FID2', 108.0, 131.0)
at('FID3', 50.0, 4.0)


# ---------------------------------------------------------------- high-side driver cells
def cell(x0, y, ra, qn, rb, rc, qp, rout):
    """signal enters at the right (x0), output leaves at the left.
    ra: GPIO->QN base, qn NPN, rb QN collector->QP base, rc +9V->QP base,
    qp PNP (+9V emitter), rout: pull-down to -21 V (VFD) or 100 R series (lamp)."""
    at(ra, x0 - 1.6, y, 180)
    at(qn, x0 - 5.4, y, 180)
    at(rb, x0 - 9.1, y, 180)
    at(rc, x0 - 11.0, y + 2.7, 0)
    at(qp, x0 - 12.9, y, 180)
    at(rout, x0 - 16.6, y, 180)


# VFD channel order = gen_capture VFD list: refs Q8/Q9 + R44..R47 for the first, +2 / +4 per channel
VFD_ROWS = []
for i in range(12):
    q, r = 8 + 2 * i, 44 + 4 * i
    row, col = i // 2, i % 2
    x0 = (35.0, 55.0)[col]
    y = 21.0 + row * 7.6
    cell(x0, y, 'R%d' % r, 'Q%d' % q, 'R%d' % (r + 1), 'R%d' % (r + 2), 'Q%d' % (q + 1), 'R%d' % (r + 3))
at('JP3', 14.6, 20.0, 90)          # S705-2: F / filament
at('JP4', 14.6, 39.8, 90)          # S705-7: filament / F

# lamp cells (Q32..Q41, R92..R111)
for i, (x0, y) in enumerate(((82.0, 15.5), (102.0, 15.5), (122.0, 15.5), (82.0, 23.0), (102.0, 23.0))):
    q, r = 32 + 2 * i, 92 + 4 * i
    cell(x0, y, 'R%d' % r, 'Q%d' % q, 'R%d' % (r + 1), 'R%d' % (r + 2), 'Q%d' % (q + 1), 'R%d' % (r + 3))

# keyboard series resistors under S701 pins 2..8
for i in range(7):
    at('R%d' % (112 + i), 16.0 + (i + 1) * 3.96, 14.4, 90)

# ---------------------------------------------------------------- MCU + power
MX, MY = 72.0, 70.0
at('U2', MX, MY, 0)
# +3V3 island on In2.Cu (board-relative mm), see build_pcb.py
ISLAND_3V3 = ((58.0, 56.0), (92.0, 56.0), (92.0, 77.0), (58.0, 77.0))
at('C7', MX + 3.2, MY + 6.4, 0)        # VDD 24
at('C8', MX + 6.4, MY - 3.4, 90)       # VDD 36
at('C9', MX - 3.4, MY - 6.4, 0)        # VDD 48
at('C10', MX - 5.6, MY + 6.6, 0)       # VDDA 9 / VBAT 1, off the left fan-out
at('C11', MX + 6.0, MY - 7.6, 0)       # 10 u bulk
at('C12', 89.4, 57.6, 0)               # NRST, beside J1 pin 4 (off the MCU fan-out)
at('R1', MX + 0.6, MY - 7.4, 90)       # BOOT0
at('J1', 86.0, 50.0, 0)                # WCH-LinkE header, pins downwards
at('R2', MX + 1.0, MY + 9.0, 90)       # ALIVE
at('D3', MX + 1.0, MY + 12.6, 90)

at('U1', 98.0, 64.0, 0)                # AMS1117-3.3
at('C5', 98.0, 58.0, 0)
at('C6', 92.0, 68.5, 90)
at('D1', 107.5, 72.2, 180)             # P401-1 +9.6 V -> +9 V
at('C1', 107.5, 66.0, 0)
at('C2', 107.5, 77.8, 0)
at('D2', 17.0, 90.0, 180)              # P704-3 +9.6 V -> +9 V
at('C3', 17.0, 94.0, 0)                # -21 V
at('C4', 17.0, 97.0, 0)
at('R119', 17.0, 113.8, 0)             # AUDIO CONTROL out (P704-9)

# 9 V -> 3.3 V input shifter, just below the MCU
at('U3', 66.0, 90.0, 0)
at('C13', 61.0, 86.0, 90)

# 3.3 V -> 9 V output shifters (Q1-Q4)
for i in range(4):
    x, y = 77.0, 79.5 + i * 5.2
    q, r = 1 + i, 3 + 3 * i
    at('R%d' % r, x + 1.6, y, 0)                 # CMD -> base
    at('R%d' % (r + 1), x + 1.6, y + 2.0, 0)     # base pull-down
    at('Q%d' % q, x + 5.4, y, 0)
    at('R%d' % (r + 2), x + 9.1, y, 180)         # +9 V pull-up -> N*

# ---------------------------------------------------------------- mechanism glue
LOGIC = {'U4': (70.0, 106.0), 'U6': (86.0, 106.0), 'U5': (70.0, 121.0), 'U7': (86.0, 121.0)}
for r, (x, y) in LOGIC.items():
    at(r, x, y, 0)
for c, u in (('C21', 'U4'), ('C22', 'U5'), ('C23', 'U6'), ('C24', 'U7')):
    x, y = LOGIC[u]
    at(c, x + 4.9, y - 3.2, 90)

# input RCs between P403 and the logic (HOME, SCAN, PLAY, A-B)
row = ['R16', 'R17', 'C16', 'R18', 'R19', 'C17', 'R22', 'R23', 'R24', 'C19', 'R25', 'R26', 'C20']
for i, r in enumerate(row):
    at(r, 62.0 + (i % 7) * 4.2, 130.0 + (i // 7) * 3.0, 0)
# SCAN ENABLE near P401-5 (y 88.0)
at('R20', 108.0, 86.0, 0)
at('R21', 108.0, 89.0, 0)
at('C18', 104.0, 91.5, 90)
# RUN / START MECH driver near P401-6 (y 92.0)
at('R27', 98.0, 97.0, 0)
at('C25', 100.5, 100.5, 90)
at('Q5', 104.0, 96.5, 0)
at('R28', 108.5, 95.0, 90)
# STOP driver, output up to P402-1 (y 33.7)
at('R29', 97.0, 52.0, 0)
at('C26', 93.5, 52.0, 90)
at('Q6', 101.0, 51.5, 0)
at('R30', 105.5, 48.0, 90)
# P402 loads: K401 opto, music / index LEDs
at('U8', 100.0, 40.0, 90)
at('R31', 108.5, 41.0, 90)
at('C27', 104.5, 37.0, 0)
at('R32', 94.0, 32.0, 90)
at('D6', 94.0, 36.5, 90)
at('R33', 90.0, 32.0, 90)
at('D7', 90.0, 36.5, 90)
# pass-through jumpers
at('JP1', 110.0, 62.0, 90)        # P402-6 <-> P401-7
at('JP2', 110.0, 82.5, 90)        # A-B <-> P401-3
at('TP1', 90.0, 132.0)            # P403-3 home N.O.

# ---------------------------------------------------------------- encoder stage (bottom left)
at('U9', 40.0, 120.0, 0)
at('RV1', 28.0, 112.0, 0)
at('D4', 30.0, 100.0, 0)          # +9.6 V -> VMAINS
at('C14', 36.0, 100.0, 90)
at('C15', 45.5, 116.0, 90)        # 556 decoupling, next to pin 14
at('R15', 22.0, 104.0, 90)
at('D5', 22.0, 108.0, 90)         # LED #4 power
enc = ['R34', 'R35', 'C28', 'R36', 'R37', 'C29', 'R38', 'D9',
       'R39', 'C30', 'C31', 'C32', 'R40', 'D10', 'R41', 'C33',
       'C34', 'R42', 'D11', 'R43']
for i, r in enumerate(enc):
    rot = 90 if r.startswith('D') else 0
    at(r, 48.0 + (i % 4) * 4.4, 104.0 + (i // 4) * 4.0, rot)
at('Q7', 52.0, 128.0, 0)
at('D8', 46.0, 130.0, 0)
at('D12', 30.0, 126.0, 90)        # LED #5 timer
