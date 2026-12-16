#!/usr/bin/env python3
"""Routing acceptance checks that KiCad's DRC does not make.

  check_routing.py board.kicad_pcb

1. vias on SMD pads: none allowed except the thermal arrays inside a part's exposed pad (its largest pad when that is 4x the median pad)
2. corners: a track may turn 45 degrees; a 90 degree or sharper corner is reported, split into
   those with a via or pad under the vertex (hidden, cannot be chamfered) and the rest
Exit 4 if a via sits on a pad outside the exposed pads, or a visible sharp corner is left.
"""
import math
import re
import sys
from collections import defaultdict
import pcbnew

mm, tomm = pcbnew.FromMM, pcbnew.ToMM


def main():
    path = sys.argv[1]
    b = pcbnew.LoadBoard(path)
    text = open(path).read()
    vias = [(float(x), float(y), float(s)) for x, y, s in
            re.findall(r'\(via\s+\(at ([-\d.]+) ([-\d.]+)\)\s+\(size ([\d.]+)\)', text)]
    pads = [(f.GetReference(), p) for f in b.GetFootprints() for p in f.Pads()
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
    bad, thermal = [], 0
    ep = {}                                   # each part's largest pad: its exposed pad, if any
    for f in b.GetFootprints():
        big = max(f.Pads(), key=lambda p: p.GetSize(pcbnew.F_Cu).x * p.GetSize(pcbnew.F_Cu).y, default=None)
        areas = sorted(p.GetSize(pcbnew.F_Cu).x * p.GetSize(pcbnew.F_Cu).y for p in f.Pads())
        if big is not None and len(areas) > 4 and big.GetSize(pcbnew.F_Cu).x * big.GetSize(pcbnew.F_Cu).y >= 4 * areas[len(areas) // 2]:
            ep[f.GetReference()] = big
    for x, y, s in vias:
        pos = pcbnew.VECTOR2I(mm(x), mm(y))
        for ref, p in pads:
            if p.HitTest(pos, mm(s / 2)):
                if ref in ep and ep[ref].HitTest(pos, 0):
                    thermal += 1
                else:
                    bad.append('%s.%s [%s] at (%.2f, %.2f)' % (ref, p.GetNumber(), p.GetNetname().split('/')[-1], x, y))
                break
    print('vias on pads: %d (+%d thermal vias in exposed pads, allowed)' % (len(bad), thermal))
    for s in bad[:12]:
        print('    ' + s)

    T = [b.Tracks()[i] for i in range(len(b.Tracks()))]
    segs = [t for t in T if t.GetClass() == 'PCB_TRACK']
    vias_nm = [(t.GetPosition(), t.Cast().GetWidth(pcbnew.F_Cu) // 2) for t in T if t.GetClass() == 'PCB_VIA']
    allpads = [p for f in b.GetFootprints() for p in f.Pads()]
    ends = defaultdict(list)
    for t in segs:
        for w, p in ((0, t.GetStart()), (1, t.GetEnd())):
            ends[(t.GetLayer(), p.x, p.y)].append((t, w))
    hidden = visible = 0
    where = []
    for (layer, x, y), lst in ends.items():
        if len(lst) != 2 or lst[0][0] is lst[1][0]:
            continue
        (ta, wa), (tb, wb) = lst
        if ta.GetNetCode() != tb.GetNetCode():
            continue
        vec = lambda t, w: ((t.GetEnd() if w == 0 else t.GetStart()).x - x, (t.GetEnd() if w == 0 else t.GetStart()).y - y)
        va, vb = vec(ta, wa), vec(tb, wb)
        la, lb = math.hypot(*va), math.hypot(*vb)
        if la == 0 or lb == 0:
            continue
        c = (va[0] * vb[0] + va[1] * vb[1]) / (la * lb)
        if c > 0.99:                          # two overlapping segments, not a corner
            continue
        turn = 180 - math.degrees(math.acos(max(-1, min(1, c))))
        if turn < 80:
            continue
        q = pcbnew.VECTOR2I(x, y)
        under = any(math.hypot(q.x - v.x, q.y - v.y) <= r + ta.GetWidth() for v, r in vias_nm) or \
            any(p.HitTest(q, ta.GetWidth() // 2 + mm(0.05)) for p in allpads if p.IsOnLayer(layer))
        if under:
            hidden += 1
        else:
            visible += 1
            where.append('%s %s at (%.2f, %.2f) turn %d' % (ta.GetNetname().split('/')[-1], ta.GetLayerName(), tomm(x), tomm(y), round(turn)))
    print('sharp corners (turn >= 80 degrees): %d visible, %d under a via or pad' % (visible, hidden))
    for s in where[:12]:
        print('    ' + s)
    sys.exit(4 if bad or visible else 0)


if __name__ == '__main__':
    main()
