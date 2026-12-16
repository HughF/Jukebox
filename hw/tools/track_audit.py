#!/usr/bin/env python3
"""Find badly shaped tracks that DRC passes.

  track_audit.py board.kicad_pcb

Per net (plane nets GND/+3V3 excluded from the detour check):
  detour     routed copper length / minimum spanning tree of the net's pads > 1.6
  acute      a turn sharper than 90 degrees (interior angle < 90) at a plain vertex
  zigzag     a segment shorter than 0.25 mm between two turns
  stub       a track end touching nothing (no pad, via or other track)
  backtrack  two consecutive segments that fold back on each other (turn > 150)
  vias       vias used on the net (count), and layer changes on 2-pin nets
  under-ic   a track or via inside an IC's body outline (between its pad rows)
"""
import math, sys
from collections import defaultdict
import pcbnew

tomm = pcbnew.ToMM


def main():
    b = pcbnew.LoadBoard(sys.argv[1])
    T = [b.Tracks()[i] for i in range(len(b.Tracks()))]
    segs = [t for t in T if t.GetClass() == 'PCB_TRACK']
    vias = [t for t in T if t.GetClass() == 'PCB_VIA']
    pads = [p for f in b.GetFootprints() for p in f.Pads()]
    bynet = defaultdict(list)
    for s in segs:
        bynet[s.GetNetname()].append(s)
    vnet = defaultdict(list)
    for v in vias:
        vnet[v.GetNetname()].append(v)
    pnet = defaultdict(list)
    for p in pads:
        if p.GetNetname():
            pnet[p.GetNetname()].append(p)

    def mst(pts):
        if len(pts) < 2:
            return 0.0
        inn, tot = {0}, 0.0
        d = {i: math.dist(pts[0], pts[i]) for i in range(1, len(pts))}
        while d:
            j = min(d, key=d.get)
            tot += d.pop(j)
            inn.add(j)
            for k in d:
                d[k] = min(d[k], math.dist(pts[j], pts[k]))
        return tot

    issues = []
    for net, ss in sorted(bynet.items()):
        short = net.split('/')[-1]
        L = sum(tomm(s.GetLength()) for s in ss)
        pp = [(tomm(p.GetPosition().x), tomm(p.GetPosition().y)) for p in pnet[net]]
        m = mst(pp)
        if short not in ('GND', '+3V3') and m > 0 and L / m > 1.6:
            issues.append(('detour', short, '%.1f mm routed for %.1f mm direct (x%.1f), %d vias' % (L, m, L / m, len(vnet[net]))))
        ends = defaultdict(list)
        for s in ss:
            for w, p in ((0, s.GetStart()), (1, s.GetEnd())):
                ends[(s.GetLayer(), p.x, p.y)].append((s, w))
        for (layer, x, y), lst in ends.items():
            q = pcbnew.VECTOR2I(x, y)
            where = '(%.2f, %.2f) %s' % (tomm(x), tomm(y), b.GetLayerName(layer))
            if len(lst) == 1:
                touch = any(p.HitTest(q) and p.IsOnLayer(layer) for p in pnet[net]) or \
                    any(math.dist((v.GetPosition().x, v.GetPosition().y), (x, y)) <= v.Cast().GetWidth(pcbnew.F_Cu) / 2 for v in vnet[net]) or \
                    any(o is not lst[0][0] and o.GetLayer() == layer and o.HitTest(q, 0) for o in ss)
                if not touch:
                    issues.append(('stub', short, where))
                continue
            if len(lst) != 2:
                continue
            (a, wa), (c, wc) = lst
            va = ((a.GetEnd() if wa == 0 else a.GetStart()).x - x, (a.GetEnd() if wa == 0 else a.GetStart()).y - y)
            vc = ((c.GetEnd() if wc == 0 else c.GetStart()).x - x, (c.GetEnd() if wc == 0 else c.GetStart()).y - y)
            la, lc = math.hypot(*va), math.hypot(*vc)
            if not la or not lc:
                continue
            interior = math.degrees(math.acos(max(-1, min(1, (va[0] * vc[0] + va[1] * vc[1]) / (la * lc)))))
            onpad = any(p.HitTest(q) and p.IsOnLayer(layer) for p in pnet[net])
            if interior < 30 and not onpad:
                issues.append(('backtrack', short, '%s interior %d deg' % (where, interior)))
            elif interior < 90 and not onpad:
                issues.append(('acute', short, '%s interior %d deg' % (where, interior)))
        # zigzag: short segment with turns at both ends
        for s in ss:
            if tomm(s.GetLength()) < 0.25:
                n0 = len(ends[(s.GetLayer(), s.GetStart().x, s.GetStart().y)])
                n1 = len(ends[(s.GetLayer(), s.GetEnd().x, s.GetEnd().y)])
                if n0 == 2 and n1 == 2:
                    issues.append(('zigzag', short, '%.2f mm segment at (%.2f, %.2f) %s' % (
                        tomm(s.GetLength()), tomm(s.GetStart().x), tomm(s.GetStart().y), s.GetLayerName())))
        if len(pnet[net]) == 2 and len(vnet[net]) >= 2 and short not in ('GND', '+3V3'):
            issues.append(('vias', short, '%d vias on a 2-pad net' % len(vnet[net])))
    # tracks / vias under an IC body (between its pad rows): the body box from F.Fab
    for f in b.GetFootprints():
        if not f.GetReference().startswith('U') or len(f.Pads()) < 6:
            continue
        fab = [g for g in f.GraphicalItems() if g.GetLayer() in (pcbnew.F_Fab, pcbnew.B_Fab)]
        if not fab:
            continue
        bb = fab[0].GetBoundingBox()
        for g in fab[1:]:
            bb.Merge(g.GetBoundingBox())
        bb.Inflate(-pcbnew.FromMM(0.15))
        for s in segs:
            mid = pcbnew.VECTOR2I((s.GetStart().x + s.GetEnd().x) // 2, (s.GetStart().y + s.GetEnd().y) // 2)
            if s.IsOnLayer(f.GetLayer()) and bb.Contains(mid) and not any(p.HitTest(mid) for p in f.Pads()):
                issues.append(('under-ic', s.GetNetname().split('/')[-1], '%s body, track at (%.2f, %.2f)' % (
                    f.GetReference(), tomm(mid.x), tomm(mid.y))))
        for v in vias:
            if bb.Contains(v.GetPosition()):
                issues.append(('under-ic', v.GetNetname().split('/')[-1], '%s body, via at (%.2f, %.2f)' % (
                    f.GetReference(), tomm(v.GetPosition().x), tomm(v.GetPosition().y))))
    for k in ('detour', 'backtrack', 'acute', 'zigzag', 'stub', 'vias', 'under-ic'):
        lst = [i for i in issues if i[0] == k]
        print('%-9s %d' % (k, len(lst)))
        for _, n, d in lst:
            print('    %-12s %s' % (n, d))


if __name__ == '__main__':
    main()
