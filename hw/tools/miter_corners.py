#!/usr/bin/env python3
"""No 90 degree bends: chamfer every sharp corner of a routed board.

  miter_corners.py board.kicad_pcb [out.kicad_pcb]     # no out = report only

A track corner is fine when the track turns 45 degrees (interior angle 135). A 90 or 135 degree
TURN is replaced by a short segment along the bisector of the two directions, which turns a
90 degree corner into two 45 degree ones: horizontal -> 45 degree diagonal -> vertical, or a
diagonal V -> a short straight segment. Only plain corners are touched: the two segments must be
the same net and layer (the chamfer takes the thinner width), and nothing else (via, pad, third segment) may sit on the vertex.
Chamfering moves copper away from the outside of the bend and towards the inside, so run DRC after.
"""
import math
import sys
from collections import defaultdict
import pcbnew

nm = pcbnew.FromMM
CUT_MM = 0.4          # distance cut back along each segment (at most 45% of the shorter one)


def turn_deg(a, b):
    """turn angle between direction vectors a and b, degrees"""
    d = math.degrees(math.atan2(a[0] * b[1] - a[1] * b[0], a[0] * b[0] + a[1] * b[1]))
    return abs(d)


def one_pass(b, apply):
    """-> (corner stats, sharp corners, chamfered, skipped)"""
    allt = [b.Tracks()[i] for i in range(len(b.Tracks()))]     # GetTracks() breaks on this SWIG build
    tracks = [t for t in allt if t.GetClass() == 'PCB_TRACK']
    ends = defaultdict(list)                 # (layer, x, y) -> [(track, which end)]
    for t in tracks:
        for w, p in ((0, t.GetStart()), (1, t.GetEnd())):
            ends[(t.GetLayer(), p.x, p.y)].append((t, w))
    vias = [(t.GetPosition(), t.Cast().GetWidth(pcbnew.F_Cu) // 2) for t in allt if t.GetClass() == 'PCB_VIA']
    pads = [p for f in b.GetFootprints() for p in f.Pads()]

    def blocked_at(x, y, w, layer):          # a via, or pad copper on this layer, under the vertex
        q = pcbnew.VECTOR2I(x, y)
        if any(math.hypot(q.x - v.x, q.y - v.y) <= r + w for v, r in vias):
            return True
        return any(p.HitTest(q, w // 2 + nm(0.05)) for p in pads if p.IsOnLayer(layer))
    stats = defaultdict(int)
    todo = []
    for (layer, x, y), lst in ends.items():
        if len(lst) != 2:
            continue
        (ta, wa), (tb, wb) = lst
        if ta is tb or ta.GetNetCode() != tb.GetNetCode():
            continue
        def vec(t, w):                       # direction away from the vertex
            o = t.GetEnd() if w == 0 else t.GetStart()
            return (o.x - x, o.y - y)
        va, vb = vec(ta, wa), vec(tb, wb)
        la, lb = math.hypot(*va), math.hypot(*vb)
        if la == 0 or lb == 0:
            continue
        turn = 180 - math.degrees(math.acos(max(-1, min(1, (va[0] * vb[0] + va[1] * vb[1]) / (la * lb)))))
        stats[round(turn)] += 1
        if turn >= 80 and not blocked_at(x, y, ta.GetWidth(), layer):
            todo.append((layer, x, y, ta, wa, tb, wb, va, vb, la, lb))
    sharp = sum(v for k, v in stats.items() if k >= 80)
    done = skipped = 0
    if apply:
        for layer, x, y, ta, wa, tb, wb, va, vb, la, lb in todo:
            c = min(nm(CUT_MM), 0.45 * la, 0.45 * lb)
            if c < nm(0.03):
                skipped += 1
                continue
            ia = pcbnew.VECTOR2I(int(x + va[0] / la * c), int(y + va[1] / la * c))
            ib = pcbnew.VECTOR2I(int(x + vb[0] / lb * c), int(y + vb[1] / lb * c))
            (ta.SetStart if wa == 0 else ta.SetEnd)(ia)
            (tb.SetStart if wb == 0 else tb.SetEnd)(ib)
            s = pcbnew.PCB_TRACK(b)
            s.SetStart(ia)
            s.SetEnd(ib)
            s.SetLayer(layer)
            s.SetWidth(min(ta.GetWidth(), tb.GetWidth()))
            s.SetNet(ta.GetNet())
            b.Add(s)
            done += 1
    return stats, sharp, done, skipped, len(todo)


def main():
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else None
    b = pcbnew.LoadBoard(src)
    stats, sharp, _, _, movable = one_pass(b, False)
    print('corners by turn angle (deg): ' + ', '.join('%d: %d' % (k, v) for k, v in sorted(stats.items()) if k >= 40))
    print('%d corner(s) of 80 degrees or more; %d of them free of vias/pads' % (sharp, movable))
    if dst is None:
        return
    for n in range(1, 5):
        stats, sharp, done, skipped, movable = one_pass(b, True)
        print('pass %d: chamfered %d, skipped %d (segments too short)' % (n, done, skipped))
        if not done:
            break
    stats, sharp, _, _, movable = one_pass(b, False)
    print('left: %d corner(s) of 80 degrees or more (%d free of vias/pads)' % (sharp, movable))
    pcbnew.SaveBoard(dst, b, True)


if __name__ == '__main__':
    main()
