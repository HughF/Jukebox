#!/usr/bin/env python3
"""Turn kicad-cli's pos CSV into JLCPCB's CPL layout.

  jlc_cpl.py kicad-pos.csv out-cpl.csv

JLC wants Designator, Mid X, Mid Y, Layer, Rotation. Fiducials and solder jumpers are dropped:
they have no BOM line, so JLC would only flag them as unmatched.
"""
import csv, sys

rows = list(csv.DictReader(open(sys.argv[1])))
with open(sys.argv[2], 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Designator', 'Comment', 'Footprint', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    for r in rows:
        if r['Ref'].startswith(('FID', 'JP')):
            continue
        w.writerow([r['Ref'], r['Val'], r['Package'], r['PosX'] + 'mm', r['PosY'] + 'mm',
                    r['Side'].capitalize(), r['Rot']])
print('CPL: %d placements' % sum(1 for r in rows if not r['Ref'].startswith(('FID', 'JP'))))
