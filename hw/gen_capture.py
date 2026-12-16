#!/usr/bin/env python3
"""Generate the jukebox controller schematic. THIS FILE IS THE NETLIST.

  ** It OVERWRITES jukebox.kicad_sch and its sheets. Do not re-run once the
  ** schematic has been edited by hand in Eeschema.

One board replaces the Rock-Ola 481 Mechanism Controller Logic Board
#53560-A and the Profit Setter #53355-A (credit unit). Design notes and the
traced original circuits: ../docs/hardware-interface.md.

Sheets
  mcu    power in, +3V3 regulator, CH32V203C8T6, programming header,
         9 V -> 3.3 V input shifter (CD4050 at 3.3 V), 3.3 V -> 9 V output
         shifters (NPN + 10 k pull-up)
  mech   #53560-A glue kept as traced (designators of the original in the
         Description field): input conditioning, CD40106 / CD4069 / CD4081 /
         CD4011 gating, NE556 encoder one-shots, RUN / STOP drivers, K401
         (now an AC-input optocoupler), music / index / power / timer LEDs,
         P401 / P402 / P403
  disp   12 VFD line drivers: +9 V high side (MMBT3906, driven by MMBT3904
         from the MCU), 22 k pull-down to -21 V; S705 display header
  panel  5 lamp drivers (same high side, 100 R out), keyboard lines,
         S701 keyboard, S703 lamps, P704 system connector

Polarity seen by firmware (all non-inverting, all safe while the CH32 is in
reset because every NPN base then floats and is pulled down):
  RUN_CMD high   -> carousel runs (IC401 pin 20 high)
  STOP_CMD high  -> play pulse   (IC401 pin 19 high)
  OUTEN_CMD high -> enables STOP gating (IC407-13) and the 556 encoder timers
  AUDIO_CMD high -> P704-9 AUDIO CONTROL high (9 V)
  VFD / lamp GPIO high -> that line at +9 V (lit)
  inputs: CD4050 copies of the IC401 pin levels (HOME, SCAN, PLAY, A-B, ENCODER)

Run from hw/:  python3 gen_capture.py && make check
"""
import json, os, sys, uuid
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
os.environ.setdefault('JUKEBOX_SYMLIB', os.path.join(HERE, 'lib', 'jukebox.kicad_sym'))
from sexp import QStr
from schgen import Schematic, Part, snap

ROOT_FILE = 'jukebox.kicad_sch'
NS = uuid.UUID('5d0c6a1e-2b7f-4c1a-8e3d-9a4b7c2e1f60')
SHEETS = [('mcu', 'jukebox_mcu.kicad_sch', 'MCU, power, level shifters', '2'),
          ('mech', 'jukebox_mech.kicad_sch', 'Mechanism glue (#53560-A as traced)', '3'),
          ('disp', 'jukebox_disp.kicad_sch', 'VFD drivers + S705', '4'),
          ('panel', 'jukebox_panel.kicad_sch', 'Lamps, keyboard, P704', '5')]
RUUID = str(uuid.uuid5(NS, 'root'))
S = Schematic(RUUID, [(n, f, str(uuid.uuid5(NS, n)), t, p) for n, f, t, p in SHEETS])

R0603, C0603, C1206 = ('Resistor_SMD:R_0603_1608Metric', 'Capacitor_SMD:C_0603_1608Metric',
                       'Capacitor_SMD:C_1206_3216Metric')
SOT23 = 'Package_TO_SOT_SMD:SOT-23'

# LCSC numbers (JLC Basic unless noted)
RLCSC = {'100': 'C22775', '560': 'C23204', '1k': 'C21190', '2.2k': 'C4190', '2.7k': 'C13167',
         '4.7k': 'C23162', '10k': 'C25804', '22k': 'C31850', '33k': 'C4216', '47k': 'C25819',
         '100k': 'C25803'}
CLCSC = {'470p': 'C1620', '10n': 'C57112', '22n': 'C21122', '100n': 'C14663', '470n': 'C1623'}

_n = defaultdict(int)


def ref(prefix):
    _n[prefix] += 1
    return '%s%d' % (prefix, _n[prefix])


def F(lcsc, desc=None, **kw):
    d = {'LCSC': lcsc}
    if desc:
        d['Description'] = desc
    d.update(kw)
    return d


def R(val, a, b, desc=None, fp=R0603, lcsc=None, rot=90):
    return Part(ref('R'), 'Device:R', val, fp, {1: a, 2: b}, rot=rot,
                fields=F(lcsc or RLCSC[val], desc))


def C(val, a, b, desc=None, fp=C0603, lcsc=None, rot=90):
    return Part(ref('C'), 'Device:C', val, fp, {1: a, 2: b}, rot=rot,
                fields=F(lcsc or CLCSC[val], desc))


def NPN(b, c, e, desc=None, val='MMBT3904', lcsc='C20526', lib='Transistor_BJT:MMBT3904'):
    return Part(ref('Q'), lib, val, SOT23, {1: b, 2: e, 3: c}, fields=F(lcsc, desc))


def PNP(b, c, e, desc=None):
    return Part(ref('Q'), 'Transistor_BJT:MMBT3906', 'MMBT3906', SOT23, {1: b, 2: e, 3: c},
                fields=F('C7420354', (desc or '') + ' (Extended)'))


def LED(a, k, colour, desc):
    lc = {'red': 'C84256', 'green': 'C2297'}[colour]
    return Part(ref('D'), 'Device:LED', colour, 'LED_SMD:LED_0805_2012Metric', {1: k, 2: a}, rot=90,
                fields=F(lc, desc))


def DIO(a, k, desc, kind='1N4148W'):
    fp, lc = {'1N4148W': ('Diode_SMD:D_SOD-123', 'C81598'), 'M7': ('Diode_SMD:D_SMA', 'C95872')}[kind]
    return Part(ref('D'), 'Device:D', kind, fp, {1: k, 2: a}, rot=90, fields=F(lc, desc))


def KK(pins, nets, desc, horizontal):
    n = len(nets)
    fp = ('Connector_Molex:Molex_KK-396_A-41792-%04d_1x%02d_P3.96mm_Horizontal' if horizontal else
          'Connector_Molex:Molex_KK-396_A-41791-%04d_1x%02d_P3.96mm_Vertical') % (n, n)
    mpn = ('Molex 26-60-5%03d (KK-396 right angle)' if horizontal else
           'Molex 26-60-4%03d (KK-396 vertical)') % (n * 10)
    return Part(ref('J'), 'Connector_Generic:Conn_01x%02d' % n, pins, fp,
                {i + 1: nets[i] for i in range(n)}, bom=False,
                fields=dict(Description=desc + '; hand-fit THT, ' + mpn, MPN=mpn))


def put(sh, x, y, part, rot=None):
    part.at = (snap(x), snap(y))
    if rot is not None:
        part.rot = rot
    S.add(sh, part)
    return part


def grid(sh, x0, y0, parts, cols, dx=38.1, dy=17.78):
    for i, p in enumerate(parts):
        put(sh, x0 + (i % cols) * dx, y0 + (i // cols) * dy, p)


# =================================================================== mcu sheet
SH = 'mcu'
# power in: +9.6 V from the mechanism system cable (P401-1) and from the
# Profit Setter's system cable (P704-3), each through a 1N4002-class diode
# as #53560-A did (D412).
put(SH, 30.48, 40.64, DIO('V96', '+9V', 'D412 on #53560-A: P401-1 +9.6 V -> +9 V logic', 'M7'))
put(SH, 30.48, 60.96, DIO('V96B', '+9V', 'P704-3 +9.6 V (was the Profit Setter feed, CR702) -> +9 V', 'M7'))
grid(SH, 60.96, 40.64, [
    C('22u', '+9V', 'GND', '+9 V bulk (C434 100 uF on #53560-A)', C1206, 'C12891'),
    C('22u', '+9V', 'GND', '+9 V bulk', C1206, 'C12891'),
    C('4.7u', 'VNEG21', 'GND', '-21 V (P704-4) VFD pull-down rail, 50 V', C1206, 'C29823'),
    C('100n', 'VNEG21', 'GND'),
], 2)
put(SH, 157.48, 45.72, Part('U1', 'Regulator_Linear:AMS1117-3.3', 'AMS1117-3.3', None,
    {1: 'GND', 2: '+3V3', 3: '+9V'}, fields=F('C6186', '3.3 V for the CH32 and the CD4050; ~30 mA')))
grid(SH, 190.5, 40.64, [
    C('10u', '+9V', 'GND', 'AMS1117 input', C1206, 'C13585'),
    C('22u', '+3V3', 'GND', 'AMS1117 output (>= 22 uF)', C1206, 'C12891'),
], 1)

_n['U'] = 1
put(SH, 109.22, 157.48, Part(ref('U'), 'MCU_WCH_CH32V2:CH32V203CxTx', 'CH32V203C8T6',
    'Package_QFP:LQFP-48_7x7mm_P0.5mm', {
        1: '+3V3', 2: 'VFD_F', 3: 'VFD_G', 4: 'VFD_C', 5: 'VFD_A', 6: 'VFD_B', 7: 'NRST',
        8: 'GND', 9: '+3V3', 10: 'VFD_D', 11: 'VFD_E', 12: 'VFD_GRID4',
        13: 'VFD_GRID5', 14: 'VFD_GRID2', 15: 'VFD_GRID3', 16: 'VFD_GRID1', 17: 'IN_SIDE',
        18: 'IN_ENC', 19: 'IN_HOME', 20: 'ALIVE', 21: 'IN_SCAN', 22: 'IN_PLAY', 23: 'GND', 24: '+3V3',
        25: 'RUN_CMD', 26: 'STOP_CMD', 27: 'OUTEN_CMD', 28: 'AUDIO_CMD', 29: 'LAMP_ERR_IN',
        30: 'UART_TX', 31: 'LAMP_SEL_IN', 32: 'LAMP_PLAY_IN', 33: 'LAMP_COINS_IN', 34: 'SWDIO',
        35: 'GND', 36: '+3V3', 37: 'SWCLK', 38: 'LAMP_BONUS_IN', 39: 'KB2', 40: 'KB3', 41: 'KB4',
        42: 'KB5', 43: 'KB6', 44: 'BOOT0', 45: 'KB7', 46: 'KB8', 47: 'GND', 48: '+3V3'},
    fields=F('C3001172', 'CH32V203C8T6 (Extended). HSI, no crystal; PD0/PD1 (pins 5/6) used as GPIO '
             '(AFIO PD01 remap). Pin map = ../fw/ch32/board.h')))
grid(SH, 172.72, 132.08, [
    C('100n', '+3V3', 'GND', 'U2 VDD 24'), C('100n', '+3V3', 'GND', 'U2 VDD 36'),
    C('100n', '+3V3', 'GND', 'U2 VDD 48'), C('100n', '+3V3', 'GND', 'U2 VDDA 9 / VBAT 1'),
    C('10u', '+3V3', 'GND', 'U2 bulk', C1206, 'C13585'),
    C('100n', 'NRST', 'GND', 'reset filter (internal pull-up)'),
    R('10k', 'BOOT0', 'GND', 'BOOT0 low: boot from flash'),
], 2)
put(SH, 248.92, 132.08, Part(ref('J'), 'Connector_Generic:Conn_01x06', 'WCH-LinkE',
    'Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical',
    {1: '+3V3', 2: 'SWDIO', 3: 'SWCLK', 4: 'NRST', 5: 'UART_TX', 6: 'GND'}, bom=False,
    fields=dict(Description='Programming / debug: 3V3, SWDIO, SWCLK, NRST, UART1 TX (115200), GND; hand-fit')))
put(SH, 248.92, 172.72, R('1k', 'ALIVE', 'ALIVE_A', 'alive LED (firmware heartbeat)'))
put(SH, 279.4, 172.72, LED('ALIVE_A', 'GND', 'green', 'ALIVE: blinks while the firmware runs'))

# 9 V -> 3.3 V: CD4050 at VDD = 3.3 V (inputs tolerate 18 V); copies the IC401 pin levels
put(SH, 307.34, 76.2, Part(ref('U'), 'jukebox:CD4050B', 'CD4050BDR', None, {
    3: 'HOME_L', 2: 'IN_HOME', 5: 'SCAN_L', 4: 'IN_SCAN', 7: 'AB_F', 6: 'IN_SIDE',
    9: 'ENC_L', 10: 'IN_ENC', 11: 'PLAY_L', 12: 'IN_PLAY', 14: 'GND', 15: None,
    13: None, 16: None, 1: '+3V3', 8: 'GND'},
    fields=F('C352821', '9 V -> 3.3 V input shifter at VDD 3.3 V (replaces IC401\'s input pins); '
             'A-B taken straight from its RC (IC405 dropped: same buffer)')))
put(SH, 355.6, 60.96, C('100n', '+3V3', 'GND', 'U3 decoupling'))

# 3.3 V -> 9 V: NPN + 10 k pull-up; the 9 V side re-inverts where needed
_shift = [('RUN_CMD', 'NRUN', 'RUN (IC401 pin 20) -> NRUN drives IC408-5 directly (IC408 8,9->10 not needed)'),
          ('STOP_CMD', 'NSTOP', 'STOP (IC401 pin 19) -> IC404 spare inverter -> IC407-5'),
          ('OUTEN_CMD', 'NOUTEN', 'outputs enable -> IC404 spare inverter -> IC407-13 (was POWER FAIL), 556 reset'),
          ('AUDIO_CMD', 'NAUDIO', 'AUDIO CONTROL -> IC404 spare inverter -> 1 k -> P704-9')]
for i, (cmd, nout, desc) in enumerate(_shift):
    y = 193.04 + i * 17.78
    base = cmd.replace('_CMD', '_B')
    put(SH, 190.5, y, R('4.7k', cmd, base, desc))
    put(SH, 228.6, y, R('100k', base, 'GND', 'base pull-down: off while the CH32 is in reset'))
    put(SH, 266.7, y, NPN(base, nout, 'GND', desc))
    put(SH, 304.8, y, R('10k', '+9V', nout, '9 V pull-up'))

# =================================================================== mech sheet
SH = 'mech'
put(SH, 360.68, 60.96, KK('P401', [
    'V96', 'GND', 'P401_3', None, 'SCAN_EN', 'START_MECH', 'P401_7', None, None, None, None, None],
    'P401 system / main mech cable (#53560-A position): 1 PINK +9.6 V, 2 logic common, 3 A-B pass-through '
    '(JP), 4 money counter (dropped), 5 SCAN ENABLE, 6 START MECH, 7 P402-6 pass-through (JP), '
    '8 wall box (dropped), 9-11 data bus (dropped), 12 battery (dropped)', True))
put(SH, 360.68, 22.86, KK('P402', ['STOP_DRV', 'INDEX_A', 'MUSIC_A', 'K401_DRV', 'P402_COM', 'P402_6'],
    'P402 to Mech Power P302 (Mech Cable #2): 1 STOP driver, 2 index LED, 3 music LED, '
    '4 K401 coil drive, 5 common, 6 P302-5 pass-through', True))
put(SH, 360.68, 147.32, KK('P403', [None, 'SCAN_SW', 'HOME_NO', 'AB_SW', 'PLAY_SW', 'OPTO_OUT',
                                   'OPTO_SUP', 'GND', 'V96', 'HOME_SW'],
    'P403 Mech Cable #3: 2 scan sw WHT-BLU, 3 home N.O. ORN-RED (not used), 4 A-B BRN, 5 service '
    'sw WHT-ORN (PLAY), 6 opto out YEL-RED, 7 opto supply TAN-GRN, 8 common, 9 +9.6 V PINK, '
    '10 home N.C. PUR-WHT', True))
put(SH, 330.2, 96.52, Part(ref('JP'), 'Jumper:SolderJumper_2_Bridged', 'P402-6 to P401-7',
    'Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm', {1: 'P402_6', 2: 'P401_7'}, bom=False,
    fields=dict(Description='Looks like a straight pass-through on #53560-A: owner to buzz out; cut if not')))
put(SH, 330.2, 109.22, Part(ref('JP'), 'Jumper:SolderJumper_2_Bridged', 'A-B to P401-3',
    'Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm', {1: 'AB_SW', 2: 'P401_3'}, bom=False,
    fields=dict(Description='The A-B node also runs towards P401-3 on #53560-A: owner to buzz out; cut if not')))
put(SH, 330.2, 172.72, Part(ref('TP'), 'Connector:TestPoint', 'HOME_NO', 'TestPoint:TestPoint_Pad_D1.5mm',
    {1: 'HOME_NO'}, bom=False, fields=dict(Description='P403-3 home N.O. contact, brought to a pad only')))

# rails as on #53560-A
put(SH, 30.48, 25.4, DIO('V96', 'VMAINS', 'D403: +9 V MAINS for the encoder stage, 556 and LEDs', 'M7'))
grid(SH, 60.96, 25.4, [C('22u', 'VMAINS', 'GND', 'VMAINS bulk', C1206, 'C12891'),
                       C('100n', 'VMAINS', 'GND', 'IC402 decoupling')], 2)
put(SH, 30.48, 45.72, R('560', 'VMAINS', 'LED4_A', 'R409'))
put(SH, 60.96, 45.72, LED('LED4_A', 'GND', 'green', 'LED #4 POWER ON (9.6 V)'))

# input conditioning (R / C designators of #53560-A in the descriptions)
grid(SH, 30.48, 66.04, [
    R('47k', '+9V', 'HOME_SW', 'R434 home pull-up'), R('100k', 'HOME_SW', 'HOME_F', 'R435'),
    C('10n', 'HOME_F', 'GND', 'C424'),
    R('47k', '+9V', 'SCAN_SW', 'R432 scan pull-up'), R('10k', 'SCAN_SW', 'SCAN_F', 'R433'),
    C('10n', 'SCAN_F', 'GND', 'C422'),
    R('1k', '+9V', 'SCAN_EN', 'R442 SCAN ENABLE pull-up (Profit Setter gone: stays high)'),
    R('10k', 'SCAN_EN', 'SCAN_ENF', 'R443'), C('10n', 'SCAN_ENF', 'GND', 'C429'),
    R('47k', '+9V', 'PLAY_SW', 'R428 service play pull-up'), R('10k', 'PLAY_SW', 'PLAY_F', 'R429'),
    C('10n', 'PLAY_F', 'GND', 'C423'),
    R('47k', '+9V', 'PLAY_F', 'R430 (K401 contact pulls PLAY_F low)'), R('47k', '+9V', 'AB_SW', 'R436 A-B pull-up'),
    R('10k', 'AB_SW', 'AB_F', 'R427'), C('10n', 'AB_F', 'GND', 'C421'),
], 3, dx=38.1, dy=15.24)

# logic ICs (#53560-A designators kept in the Value/Description)
put(SH, 160.02, 50.8, Part(ref('U'), 'jukebox:CD40106B', 'CD40106B', None, {
    5: 'HOME_F', 6: 'HOME_S', 3: 'SCAN_F', 4: 'SCAN_S', 9: 'PLAY_F', 8: 'PLAY_L',
    1: 'GND', 2: None, 11: 'GND', 10: None, 13: 'GND', 12: None, 14: '+9V', 7: 'GND'},
    fields=F('C38184', 'IC406 (74C14 on #53560-A); gates 1, 5, 6 unused (power fail / clear dropped)')))
put(SH, 160.02, 101.6, Part(ref('U'), 'jukebox:CD4069UB', 'CD4069UB', None, {
    3: 'HOME_S', 4: 'HOME_L', 9: 'SCAN_G', 8: 'SCAN_L', 5: 'PLAY_L', 6: 'NPLAY',
    1: 'NSTOP', 2: 'STOP_9', 11: 'NOUTEN', 10: 'OUTEN_9', 13: 'NAUDIO', 12: 'AUDIO_9', 14: '+9V', 7: 'GND'},
    fields=F('C93672', 'IC404; the three gates freed by the dropped oscillator / power fail now '
             're-invert the STOP, OUTEN and AUDIO level shifters')))
put(SH, 248.92, 50.8, Part(ref('U'), 'jukebox:CD4081B', 'CD4081B', None, {
    1: 'SCAN_ENF', 2: 'SCAN_S', 3: 'SCAN_G', 5: 'STOP_9', 6: 'NPLAY', 4: 'STOP_A',
    8: 'HOME_S', 9: 'STOP_A', 10: 'STOP_B', 12: 'STOP_B', 13: 'OUTEN_9', 11: 'STOP_G',
    14: '+9V', 7: 'GND'},
    fields=F('C40551', 'IC407: SCAN = SCAN·SCAN ENABLE; STOP = STOP·¬PLAY·HOME·OUTEN')))
put(SH, 248.92, 101.6, Part(ref('U'), 'jukebox:CD4011B', 'CD4011B', None, {
    5: 'NRUN', 6: 'HOME_L', 4: 'RUN_G', 1: 'GND', 2: 'GND', 3: None, 8: 'GND', 9: 'GND', 10: None,
    12: 'GND', 13: 'GND', 11: None, 14: '+9V', 7: 'GND'},
    fields=F('C48466', 'IC408: START MECH while RUN or not at home; reset gates dropped')))
grid(SH, 200.66, 25.4, [C('100n', '+9V', 'GND', 'IC406'), C('100n', '+9V', 'GND', 'IC404'),
                        C('100n', '+9V', 'GND', 'IC407'), C('100n', '+9V', 'GND', 'IC408')], 4, dx=25.4)

# output drivers
grid(SH, 200.66, 139.7, [
    R('10k', 'RUN_G', 'Q405_B', 'R448'), C('10n', 'Q405_B', 'GND', 'C433'),
    R('2.7k', 'Q405_C', 'START_MECH', 'R441'),
    R('10k', 'STOP_G', 'Q406_B', 'R447'), C('10n', 'STOP_G', 'GND', 'C432'),
    R('2.7k', 'Q406_C', 'STOP_DRV', 'R452 (2.7 k)'),
], 3, dx=38.1, dy=17.78)
put(SH, 312.42, 139.7, NPN('Q405_B', 'Q405_C', 'GND', 'Q405 RUN / START MECH driver (MPS-A06)',
                           'MMBTA06', 'C77760', 'Transistor_BJT:MMBTA06'))
put(SH, 312.42, 157.48, NPN('Q406_B', 'Q406_C', 'GND', 'Q406 STOP driver -> P402-1 (MPS-A06)',
                            'MMBTA06', 'C77760', 'Transistor_BJT:MMBTA06'))

# P402 loads: K401 reed relay -> AC-input optocoupler (coil drive voltage unknown, <= ~21 V
# from the 1/4 W 1.5 k LED resistors), music / index LEDs
put(SH, 30.48, 264.16, R('2.2k', 'K401_DRV', 'K401_IN', 'replaces R452 820 R + K401 coil: 1 W, opto ~4-9 mA at 9-21 V',
                        'Resistor_SMD:R_2512_6332Metric', 'C2999626'))
put(SH, 68.58, 264.16, C('100n', 'K401_IN', 'P402_COM', 'C435'))
put(SH, 109.22, 261.62, Part(ref('U'), 'Isolator:LTV-814', 'LTV-814S', 'Package_DIP:SMDIP-4_W9.53mm',
    {1: 'K401_IN', 2: 'P402_COM', 3: 'GND', 4: 'PLAY_F'},
    fields=F('C108051', 'K401 replacement: AC/DC input, so coil-drive polarity and AC/DC do not '
             'matter; output pulls PLAY_F low as the K401 reed contact did (Extended)')))
put(SH, 160.02, 264.16, R('1.5k', 'MUSIC_A', 'LED7_A', 'R450 1/4 W', 'Resistor_SMD:R_1206_3216Metric', 'C2930402'))
put(SH, 190.5, 264.16, LED('LED7_A', 'P402_COM', 'red', 'LED #7 MUSIC'))
put(SH, 228.6, 264.16, R('1.5k', 'INDEX_A', 'LED6_A', 'R451 1/4 W', 'Resistor_SMD:R_1206_3216Metric', 'C2930402'))
put(SH, 259.08, 264.16, LED('LED6_A', 'P402_COM', 'red', 'LED #6 INDEX'))

# encoder: opto -> Q401 -> 556 #1 (width, R410 trim) -> 556 #2 (11 ms) -> ENCODER
grid(SH, 30.48, 157.48, [
    R('4.7k', 'VMAINS', 'OPTO_SUP', 'R401 opto supply (P403-7)'),
    R('2.2k', 'OPTO_OUT', 'Q401_B', 'R411'), C('10n', 'Q401_B', 'GND', 'C402'),
    R('22k', 'Q401_B', 'GND', 'R412'), R('10k', 'VMAINS', 'ENC_Q', 'R402'),
    C('22n', 'ENC_Q', 'TRIG1', 'C401 (.027 uF on #53560-A; 22 nF: trigger edge only)'),
    R('33k', 'VMAINS', 'TRIG1', 'R403'),
    R('2.2k', 'VMAINS', 'R410_HI', 'R404'),
    C('470n', 'THR1', 'GND', 'C404 (556 #1 timing)'), C('10n', 'CV1', 'GND', 'C403'),
    C('22n', 'OUT1', 'TRIG2', 'C407 (.027 uF on #53560-A)'), R('33k', 'VMAINS', 'TRIG2', 'R405'),
    R('100k', 'VMAINS', 'THR2', 'R406'), C('100n', 'THR2', 'GND', 'C405 (556 #2: 11 ms)'),
    C('10n', 'CV2', 'GND', 'C406'), R('10k', 'RST556', 'GND', 'R407'),
    R('560', 'ENC_L', 'LED5_A', 'R408'),
], 4, dx=38.1, dy=15.24)
put(SH, 30.48, 236.22, NPN('Q401_B', 'ENC_Q', 'Q401_E', 'Q401 opto amplifier'))
put(SH, 60.96, 236.22, DIO('Q401_E', 'GND', 'D404'))
put(SH, 91.44, 236.22, DIO('TRIG1', 'VMAINS', 'D401 clamp'))
put(SH, 121.92, 236.22, DIO('TRIG2', 'VMAINS', 'D402 clamp'))
put(SH, 152.4, 236.22, DIO('OUTEN_9', 'RST556', 'D415: 556 held reset until OUTEN (was power fail)'))
put(SH, 182.88, 236.22, LED('LED5_A', 'GND', 'green', 'LED #5 TIMER OUTPUT'))
put(SH, 213.36, 233.68, Part(ref('RV'), 'Device:R_Potentiometer_Trim', '50k',
    'Potentiometer_SMD:Potentiometer_Bourns_3314J_Vertical', {1: 'R410_HI', 2: 'THR1', 3: 'THR1'},
    fields=F('C50895', 'R410 50 k trim: 556 #1 pulse width 1.1 x (2.2k + R410) x 0.47 uF = 1-27 ms; '
             'set as on the old board (3314J-1-503E, Extended)')))
put(SH, 280.67, 203.2, Part(ref('U'), 'jukebox:NE556', 'NE556', None, {
    6: 'TRIG1', 2: 'THR1', 1: 'THR1', 3: 'CV1', 4: 'RST556', 14: 'VMAINS', 7: 'GND',
    5: 'OUT1', 8: 'TRIG2', 12: 'THR2', 13: 'THR2', 11: 'CV2', 10: 'RST556', 9: 'ENC_L'},
    fields=F('C7427', 'IC402 dual timer: #1 one-shot from the opto edge, #2 11 ms pulse = ENCODER '
             '(IC401 pin 4) (Extended)')))

# =================================================================== disp sheet
SH = 'disp'
VFD = ['F', 'G', 'C', 'A', 'B', 'D', 'E', 'GRID4', 'GRID5', 'GRID2', 'GRID3', 'GRID1']


def high_side(sh, y, gpio, out, tag, x0=25.4):
    nb, pb = 'QN_%s' % tag, 'QP_%s' % tag
    put(sh, x0, y, R('4.7k', gpio, nb, tag + ' base'))
    put(sh, x0 + 38.1, y, NPN(nb, pb + 'C', 'GND', tag + ' level shift'))
    put(sh, x0 + 68.58, y, R('4.7k', pb + 'C', pb, tag + ' PNP base'))
    put(sh, x0 + 106.68, y, R('10k', '+9V', pb, tag + ' PNP base-emitter'))
    put(sh, x0 + 144.78, y, PNP(pb, out, '+9V', tag + ' +9 V high side'))


for i, s in enumerate(VFD):
    y = 22.86 + i * 20.32
    high_side(SH, y, 'VFD_' + s, 'VO_' + s, s)
    put(SH, 220.98, y, R('22k', 'VO_' + s, 'VNEG21', s + ' off: pulled to -21 V (MM57163 level)'))
put(SH, 360.68, 109.22, KK('S705', ['FIL_A', 'S705_2', 'VO_G', 'VO_C', 'VO_A', 'VO_B', 'S705_7',
                                   'VO_D', 'VO_E', 'VO_GRID4', 'VO_GRID5', 'VO_GRID2', 'VO_GRID3', 'VO_GRID1'],
    'S705 display loom (selection & display cable #53767-A), Profit Setter P705 pin order: 1/7 filament '
    '(see JP), 2 F, 3 G, 4 C, 5 A, 6 B, 8 D, 9 E, 10/11 credit grids, 12 GRID2, 13 GRID3, 14 GRID1', False))
put(SH, 312.42, 78.74, Part(ref('JP'), 'Jumper:SolderJumper_3_Bridged12', 'S705-2: F / FIL',
    'Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm', {1: 'VO_F', 2: 'S705_2', 3: 'FIL_B'},
    bom=False, fields=dict(Description='Default 1-2: S705-2 = segment F (loom drawing). Cut 1-2 and '
                           'bridge 2-3 if S705-2 is the filament (Profit Setter sheet)')))
put(SH, 312.42, 99.06, Part(ref('JP'), 'Jumper:SolderJumper_3_Bridged12', 'S705-7: FIL / F',
    'Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm', {1: 'FIL_B', 2: 'S705_7', 3: 'VO_F'},
    bom=False, fields=dict(Description='Default 1-2: S705-7 = filament. Swap together with the S705-2 jumper')))
S.note(SH, 25.4, 271.78, 'VFD lines: lit = +9 V through the MMBT3906, off = 22 k to -21 V, as the MM57163 drove them.\n'
       'Filament (2.4 V AC, centre tap biased on the regulator board) passes straight from P704-11/12 to S705.')

# =================================================================== panel sheet
SH = 'panel'
LAMPS = [('ERR', 1, 'ERROR / Reset & Reselect LED #10 (RD4)'), ('SEL', 4, 'YOUR SELECTION LED #12 (RD5)'),
         ('PLAY', 5, 'RECORD PLAYING LED #13 (RD6)'), ('COINS', 6, 'ADD MORE COINS LED #11 (RD7)'),
         ('BONUS', 7, 'BONUS LIGHTS ENABLE (not in juke.asm)')]
for i, (tag, pin, desc) in enumerate(LAMPS):
    y = 22.86 + i * 20.32
    high_side(SH, y, 'LAMP_%s_IN' % tag, 'LO_' + tag, 'L' + tag)
    put(SH, 220.98, y, R('100', 'LO_' + tag, 'LAMP_' + tag, desc + '; 100 R as R743-R746'))
s703 = [None] * 8
for tag, pin, _ in LAMPS:
    s703[pin - 1] = 'LAMP_' + tag
put(SH, 360.68, 33.02, KK('S703', s703, 'S703 lamp loom (Profit Setter P703): 1 ERROR, 4 YOUR SELECTION, '
    '5 RECORD PLAYING, 6 ADD MORE COINS, 7 BONUS LIGHTS ENABLE; 2, 3, 8 not connected', False))
for i in range(7):
    put(SH, 25.4 + (i % 4) * 38.1, 137.16 + (i // 4) * 15.24,
        R('1k', 'KB%d' % (i + 2), 'S701_%d' % (i + 2), 'keyboard line series resistor'))
put(SH, 360.68, 137.16, KK('S701', [None] + ['S701_%d' % (i + 2) for i in range(7)],
    'S701 keyboard loom to #52425-A P601: 4/3/7/8 diode-side columns, 5/6/2 rows (if the loom is 1:1; '
    'firmware maps lines, so any order works); pin 1 unused', False))
put(SH, 360.68, 205.74, KK('P704', ['GND', None, 'V96B', 'VNEG21', None, None, None, None, 'AUDIO_OUT', None,
                                   'FIL_A', 'FIL_B'],
    'P704 system connector (Profit Setter position): 1 logic ground, 3 +9.6 V, 4 -21 V, 9 AUDIO CONTROL, '
    '11/12 2.4 V AC filament; 5-7 data bus and 10 SCAN ENABLE not used', False))
put(SH, 254.0, 205.74, R('1k', 'AUDIO_9', 'AUDIO_OUT', 'R735: AUDIO CONTROL out, 9 V CMOS'))
for i in range(4):
    put(SH, 25.4 + i * 25.4, 233.68, Part('H%d' % (i + 1), 'Mechanical:MountingHole', 'MountingHole',
        'MountingHole:MountingHole_3.2mm_M3', {}, bom=False,
        fields=dict(Description='#53560-A mounting hole position (estimate)')))
for i in range(3):
    put(SH, 25.4 + i * 25.4, 254.0, Part('FID%d' % (i + 1), 'Mechanical:Fiducial', 'Fiducial',
        'Fiducial:Fiducial_1mm_Mask2mm', {}, bom=False))

S.write(HERE, ROOT_FILE, 'Rock-Ola 481 jukebox controller (CH32V203)', [
    ['text', QStr('Replaces Mechanism Controller Logic Board #53560-A + Profit Setter #53355-A.\n'
                  'See ../docs/hardware-interface.md. Generated by gen_capture.py.'),
     ['exclude_from_sim', 'no'], ['at', 25.4, 17.78, 0],
     ['effects', ['font', ['size', 1.524, 1.524]], ['justify', 'left', 'top']],
     ['uuid', QStr(str(uuid.uuid5(NS, 'roottext')))]]])
os.makedirs(os.path.join(HERE, 'build'), exist_ok=True)
with open(os.path.join(HERE, 'build', 'intended_nets.json'), 'w') as f:
    json.dump({pt.ref: pt.nets for parts in S.parts.values() for pt in parts}, f, indent=0, sort_keys=True)
print('wrote %d parts' % sum(len(v) for v in S.parts.values()))
