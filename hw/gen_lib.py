#!/usr/bin/env python3
"""Write lib/jukebox.kicad_sym: single-unit box symbols for the logic ICs.

The stock 4xxx / Timer symbols are multi-unit (one unit per gate plus a power
unit), which tools/schgen.py does not draw, so each IC here is one box with
every pin. Pinouts (all standard JEDEC 14/16-pin):

  CD4069UB, CD40106B  hex inverter: nA in 1,3,5,9,11,13 -> nY 2,4,6,8,10,12; VSS 7, VDD 14
  CD4081B, CD4011B    quad 2-input AND / NAND: 1,2->3  5,6->4  8,9->10  12,13->11; VSS 7, VDD 14
  CD4050B             hex buffer: 3->2 5->4 7->6 9->10 11->12 14->15; VDD 1, VSS 8, NC 13 16
                      (inputs may exceed VDD: used at VDD = 3.3 V as a 9 V -> 3.3 V shifter)
  NE556               DIS1 1, THR1 2, CV1 3, RST1 4, OUT1 5, TRIG1 6, GND 7,
                      TRIG2 8, OUT2 9, RST2 10, CV2 11, THR2 12, DIS2 13, VCC 14

Run from hw/:  python3 gen_lib.py
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
from sexp import QStr, dumps

SOIC14 = 'Package_SO:SOIC-14_3.9x8.7mm_P1.27mm'
SOIC16 = 'Package_SO:SOIC-16_3.9x9.9mm_P1.27mm'


def inv(name):
    left = [('1', '1A', 'input'), ('3', '2A', 'input'), ('5', '3A', 'input'),
            ('9', '4A', 'input'), ('11', '5A', 'input'), ('13', '6A', 'input'), ('14', 'VDD', 'power_in')]
    right = [('2', '1Y', 'output'), ('4', '2Y', 'output'), ('6', '3Y', 'output'),
             ('8', '4Y', 'output'), ('10', '5Y', 'output'), ('12', '6Y', 'output'), ('7', 'VSS', 'power_in')]
    return left, right


def quad2(name):
    left = [('1', '1A', 'input'), ('2', '1B', 'input'), ('5', '2A', 'input'), ('6', '2B', 'input'),
            ('8', '3A', 'input'), ('9', '3B', 'input'), ('12', '4A', 'input'), ('13', '4B', 'input')]
    right = [('3', '1Y', 'output'), (None, None, None), ('4', '2Y', 'output'), (None, None, None),
             ('10', '3Y', 'output'), (None, None, None), ('11', '4Y', 'output'), (None, None, None),
             ('14', 'VDD', 'power_in'), ('7', 'VSS', 'power_in')]
    return left, right


def buf6():
    left = [('3', 'A', 'input'), ('5', 'B', 'input'), ('7', 'C', 'input'), ('9', 'D', 'input'),
            ('11', 'E', 'input'), ('14', 'F', 'input'), ('13', 'NC', 'no_connect'), ('16', 'NC', 'no_connect')]
    right = [('2', 'G=A', 'output'), ('4', 'H=B', 'output'), ('6', 'I=C', 'output'), ('10', 'J=D', 'output'),
             ('12', 'K=E', 'output'), ('15', 'L=F', 'output'), ('1', 'VDD', 'power_in'), ('8', 'VSS', 'power_in')]
    return left, right


def t556():
    left = [('6', 'TRIG1', 'input'), ('2', 'THR1', 'input'), ('1', 'DIS1', 'open_collector'),
            ('3', 'CV1', 'passive'), ('4', 'RST1', 'input'), ('14', 'VCC', 'power_in'), ('7', 'GND', 'power_in')]
    right = [('5', 'OUT1', 'output'), ('8', 'TRIG2', 'input'), ('12', 'THR2', 'input'),
             ('13', 'DIS2', 'open_collector'), ('11', 'CV2', 'passive'), ('10', 'RST2', 'input'),
             ('9', 'OUT2', 'output')]
    return left, right


SYMS = [
    ('CD4069UB', inv, SOIC14, 'Hex inverter, unbuffered, 3-18 V', 'https://www.ti.com/lit/ds/symlink/cd4069ub.pdf'),
    ('CD40106B', inv, SOIC14, 'Hex Schmitt-trigger inverter, 3-18 V', 'https://www.ti.com/lit/ds/symlink/cd40106b.pdf'),
    ('CD4081B', quad2, SOIC14, 'Quad 2-input AND, 3-18 V', 'https://www.ti.com/lit/ds/symlink/cd4081b.pdf'),
    ('CD4011B', quad2, SOIC14, 'Quad 2-input NAND, 3-18 V', 'https://www.ti.com/lit/ds/symlink/cd4011b.pdf'),
    ('CD4050B', lambda n: buf6(), SOIC16,
     'Hex non-inverting buffer; inputs up to 18 V regardless of VDD (down-shifter)',
     'https://www.ti.com/lit/ds/symlink/cd4050b.pdf'),
    ('NE556', lambda n: t556(), SOIC14, 'Dual 555 timer, bipolar, 4.5-16 V', 'https://www.ti.com/lit/ds/symlink/ne556.pdf'),
]

PITCH = 2.54
HALF_W = 10.16
PIN_LEN = 3.81


def eff():
    return ['effects', ['font', ['size', 1.27, 1.27]]]


def prop(k, v, x, y, hide=False):
    p = ['property', QStr(k), QStr(v), ['at', x, y, 0]]
    e = eff()
    if hide:
        e.append(['hide', 'yes'])
    p.append(e)
    return p


def symbol(name, sides, fp, desc, ds):
    left, right = sides
    n = max(len(left), len(right))
    top = (n - 1) * PITCH / 2
    top = round(round(top / 1.27) * 1.27, 2)
    h = top + PITCH
    pins = []
    for side, lst in ((0, left), (1, right)):
        for i, (num, nm, typ) in enumerate(lst):
            if num is None:
                continue
            y = round(top - i * PITCH, 2)
            x = -(HALF_W + PIN_LEN) if side == 0 else HALF_W + PIN_LEN
            ang = 0 if side == 0 else 180
            pins.append(['pin', typ, 'line', ['at', x, y, ang], ['length', PIN_LEN],
                         ['name', QStr(nm), eff()], ['number', QStr(num), eff()]])
    body = ['symbol', QStr(name + '_0_1'),
            ['rectangle', ['start', -HALF_W, h], ['end', HALF_W, -h - PITCH * 0],
             ['stroke', ['width', 0.254], ['type', 'default']], ['fill', ['type', 'background']]]]
    return ['symbol', QStr(name), ['pin_names', ['offset', 1.016]], ['exclude_from_sim', 'no'],
            ['in_bom', 'yes'], ['on_board', 'yes'],
            prop('Reference', 'U', 0, h + 1.27), prop('Value', name, 0, -h - 1.27),
            prop('Footprint', fp, 0, 0, True), prop('Datasheet', ds, 0, 0, True),
            prop('Description', desc, 0, 0, True),
            body, ['symbol', QStr(name + '_1_1')] + pins]


def main():
    lib = ['kicad_symbol_lib', ['version', 20241209], ['generator', QStr('gen_lib.py')],
           ['generator_version', QStr('10.0')]]
    for name, f, fp, desc, ds in SYMS:
        lib.append(symbol(name, f(name), fp, desc, ds))
    os.makedirs(os.path.join(HERE, 'lib'), exist_ok=True)
    with open(os.path.join(HERE, 'lib', 'jukebox.kicad_sym'), 'w') as fh:
        fh.write(dumps(lib) + '\n')
    print('wrote lib/jukebox.kicad_sym (%d symbols)' % len(SYMS))


if __name__ == '__main__':
    main()
