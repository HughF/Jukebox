#!/usr/bin/env python3
"""Tidy router output: merge collinear track fragments and cut spikes.

  clean_tracks.py in.kicad_pcb out.kicad_pcb

KRT's plane welds come out as chains of 0.05 mm grid steps, some folding back
over themselves (a spike: out along a line and back again). For each net,
layer and width, segments lying on the same straight line are merged where
they touch or overlap. Each merged run is then trimmed back to the furthest
point along it that something attaches to: a pad, a via, or the end of
another track. A spike becomes the plain track it should have been; a dead
end with nothing on it disappears.

Works on the file text (pcbnew's Remove() segfaults on this build); pads come
from pcbnew read-only. Run DRC afterwards.
"""
import math, os, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
from sexp import parse, dumps, find, QStr

EPS = 1e-4          # mm
CLEARANCE = 0.2     # mm, the board rule (krt_route.sh --clearance)


def key_line(p, q):
    """canonical (direction, offset) of the infinite line through p, q"""
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    if ux < -EPS or (abs(ux) < EPS and uy < 0):
        ux, uy = -ux, -uy
    off = p[0] * -uy + p[1] * ux
    return (round(ux, 4), round(uy, 4), round(off, 3)), (ux, uy)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    doc = parse(open(src).read())
    board = pcbnew.LoadBoard(src)
    nets = {}
    for x in doc:
        if isinstance(x, list) and x[0] == 'net':
            nets[int(x[1])] = str(x[2])
    pads_by_net = defaultdict(list)
    for f in board.GetFootprints():
        for p in f.Pads():
            pads_by_net[p.GetNetname()].append(p)

    segs, keep = [], []
    for x in doc:
        if isinstance(x, list) and x[0] == 'segment':
            s, e = find(x, 'start'), find(x, 'end')
            net = find(x, 'net')
            segs.append(dict(item=x, a=(float(s[1]), float(s[2])), b=(float(e[1]), float(e[2])),
                             w=float(find(x, 'width')[1]), layer=str(find(x, 'layer')[1]),
                             net=net[1] if net else 0))
        else:
            keep.append(x)
    vias = []
    for x in doc:
        if isinstance(x, list) and x[0] == 'via':
            at = find(x, 'at')
            net = find(x, 'net')
            vias.append(((float(at[1]), float(at[2])), float(find(x, 'size')[1]) / 2, net[1] if net else 0))

    # drop a segment lying inside another of the same net and layer, no wider than
    # it, to within one 0.05 mm grid step (KRT sometimes draws a via-to-pad run
    # twice ending 0.01 mm apart, and redraws a pre-route a grid step off its line)
    def inside(p, o, tol=0.05 + EPS):
        ax, ay = o['a']; bx, by = o['b']
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy
        u = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
        return math.hypot(p[0] - ax - u * dx, p[1] - ay - u * dy) <= tol
    dup = set()
    for i, s in enumerate(segs):
        for j, o in enumerate(segs):
            if i == j or j in dup or s['net'] != o['net'] or s['layer'] != o['layer'] or s['w'] > o['w']:
                continue
            ls, lo_ = math.dist(s['a'], s['b']), math.dist(o['a'], o['b'])
            if (ls < lo_ or (ls == lo_ and i > j)) and inside(s['a'], o) and inside(s['b'], o):
                dup.add(i)
                break
    # a track on a plane layer lying inside its own net's zone is copper the
    # plane already provides (route_planes leaves the odd one behind)
    planes = [z for z in board.Zones() if not z.GetIsRuleArea()]
    def in_plane(s):
        lid = board.GetLayerID(s['layer'])
        for z in planes:
            if z.GetNetname() == str(s['net']) and z.IsOnLayer(lid) and all(
                    z.Outline().Contains(pcbnew.VECTOR2I(pcbnew.FromMM(e[0]), pcbnew.FromMM(e[1])))
                    for e in (s['a'], s['b'])):
                return True
        return False
    nplane = 0
    for i, s in enumerate(segs):
        if i not in dup and in_plane(s):
            dup.add(i)
            nplane += 1
    ndup, before = len(dup) - nplane, len(segs)
    segs = [s for i, s in enumerate(segs) if i not in dup]

    # de-jog: KRT steps one grid cell sideways just before a pad (A -- short
    # diagonal -- B, A and B parallel, offset <= 0.08 mm). Slide the segment that
    # ends on the pad into line with the other, as long as its pad end stays
    # inside the pad, and drop the jog.
    def pkey(p):
        return (round(p[0], 4), round(p[1], 4))

    def segseg(p1, p2, q1, q2):
        """shortest distance between two segments (no crossing check needed:
        a crossing of different nets would already be a short)"""
        def pd(p, a, b):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy
            u = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
            return math.hypot(p[0] - a[0] - u * dx, p[1] - a[1] - u * dy)
        return min(pd(p1, q1, q2), pd(p2, q1, q2), pd(q1, p1, p2), pd(q2, p1, p2))

    def clear(a, b, S, lid):
        """the moved segment a-b keeps CLEARANCE to other nets' pads, vias, tracks"""
        need = CLEARANCE + S['w'] / 2 - 1e-3
        sg = pcbnew.SEG(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])),
                        pcbnew.VECTOR2I(pcbnew.FromMM(b[0]), pcbnew.FromMM(b[1])))
        for n, pl in pads_by_net.items():
            if n == str(S['net']):
                continue
            for pd_ in pl:
                if pd_.IsOnLayer(lid) and pd_.GetEffectiveShape(lid).Collide(sg, pcbnew.FromMM(need)):
                    return False
        for v, r, n in vias:
            if n != S['net'] and segseg(a, b, v, v) < r + need:
                return False
        for o in segs:
            if o['net'] != S['net'] and o['layer'] == S['layer'] and \
                    segseg(a, b, o['a'], o['b']) < need + o['w'] / 2:
                return False
        return True
    njog = 0
    changed = True
    while changed:
        changed = False
        deg = defaultdict(list)
        for s in segs:
            for e in ('a', 'b'):
                deg[(s['net'], s['layer'], pkey(s[e]))].append((s, e))
        for j in segs:
            if math.dist(j['a'], j['b']) > 0.1:
                continue
            ends = []
            for e in ('a', 'b'):
                lst = [x for x in deg[(j['net'], j['layer'], pkey(j[e]))] if x[0] is not j]
                if len(lst) != 1 or lst[0][0]['w'] != j['w']:
                    break
                ends.append(lst[0])
            if len(ends) != 2:
                continue
            (A, ea), (B, eb) = ends
            da = (A['b'][0] - A['a'][0], A['b'][1] - A['a'][1])
            db = (B['b'][0] - B['a'][0], B['b'][1] - B['a'][1])
            la, lb = math.hypot(*da), math.hypot(*db)
            if la < EPS or lb < EPS or abs(da[0] * db[1] - da[1] * db[0]) / (la * lb) > 1e-3:
                continue
            ux, uy = da[0] / la, da[1] / la
            for S, es, O, eo in ((A, ea, B, eb), (B, eb, A, ea)):
                far = 'b' if es == 'a' else 'a'
                fp = S[far]
                if len(deg[(S['net'], S['layer'], pkey(fp))]) != 1 or any(
                        math.dist(fp, v) <= r + EPS for v, r, n in vias if n == S['net']):
                    continue
                # perpendicular offset from S's line to O's line
                vx, vy = O[eo][0] - S[es][0], O[eo][1] - S[es][1]
                t_ = vx * ux + vy * uy
                ox, oy = vx - t_ * ux, vy - t_ * uy
                if math.hypot(ox, oy) > 0.08:
                    continue
                nf = (fp[0] + ox, fp[1] + oy)
                q = pcbnew.VECTOR2I(pcbnew.FromMM(nf[0]), pcbnew.FromMM(nf[1]))
                lid = board.GetLayerID(S['layer'])
                if not any(pd.IsOnLayer(lid) and pd.HitTest(q, 0) for pd in pads_by_net.get(str(S['net']), [])):
                    continue
                if not clear(nf, O[eo], S, lid):
                    continue
                S[far] = nf
                S[es] = O[eo]
                segs.remove(j)
                njog += 1
                changed = True
                break
            if changed:
                break

    groups = defaultdict(list)
    for s in segs:
        if math.dist(s['a'], s['b']) < EPS:
            continue                                  # zero-length
        k, _ = key_line(s['a'], s['b'])
        groups[(s['net'], s['layer'], s['w'], k)].append(s)

    out, after, cut = [], 0, 0.0
    for (net, layer, w, k), ss in groups.items():
        _, (ux, uy) = key_line(ss[0]['a'], ss[0]['b'])
        t = lambda p: p[0] * ux + p[1] * uy
        ivs = sorted((min(t(s['a']), t(s['b'])), max(t(s['a']), t(s['b'])), s) for s in ss)
        runs = []
        for lo, hi, s in ivs:
            if runs and lo <= runs[-1][1] + EPS:
                runs[-1][1] = max(runs[-1][1], hi)
                runs[-1][2].append(s)
            else:
                runs.append([lo, hi, [s]])
        # What the run attaches to, judged on the ORIGINAL geometry:
        #  - one of its own segment endpoints that touches a pad, a via, or any
        #    other track of the net (end or body: KiCad connects a track end
        #    landing on another track's middle)
        #  - another track's endpoint lying on the run (a T into it)
        others = [s for s in segs if s['net'] == net and s['layer'] == layer and s not in ss]
        netvias = [(p, r) for p, r, n in vias if n == net]
        padlist = [p for p in pads_by_net.get(str(net), []) if p.IsOnLayer(board.GetLayerID(layer))]

        def segdist(p, s):
            ax, ay = s['a']; bx, by = s['b']
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            u = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
            return math.hypot(p[0] - ax - u * dx, p[1] - ay - u * dy)

        def attached(p):
            if any(math.dist(p, v) <= r + EPS for v, r in netvias):
                return True
            if any(segdist(p, o) <= o['w'] / 2 + EPS for o in others):
                return True
            q = pcbnew.VECTOR2I(pcbnew.FromMM(p[0]), pcbnew.FromMM(p[1]))
            return any(pd.HitTest(q, pcbnew.FromMM(0.05)) for pd in padlist)

        for lo, hi, members in runs:
            p0 = members[0]['a']
            base = t(p0)
            pt_at = lambda v: (p0[0] + (v - base) * ux, p0[1] + (v - base) * uy)
            att = [t(e) for s in members for e in (s['a'], s['b']) if attached(e)]
            for o in others:
                for e in (o['a'], o['b']):
                    if abs((e[0] - p0[0]) * -uy + (e[1] - p0[1]) * ux) < w / 2 + EPS and lo - EPS <= t(e) <= hi + EPS:
                        att.append(t(e))
            if not att:
                continue                              # floating run: drop it
            nlo, nhi = min(att), max(att)
            cut += (nlo - lo) + (hi - nhi)
            if nhi - nlo < EPS:
                continue
            tmpl = members[0]['item']
            seg = [x if not (isinstance(x, list) and x[0] in ('start', 'end', 'uuid')) else x for x in tmpl]
            a, b = pt_at(nlo), pt_at(nhi)
            seg = [x for x in tmpl if not (isinstance(x, list) and x[0] in ('start', 'end'))]
            seg.insert(1, ['start', round(a[0], 6), round(a[1], 6)])
            seg.insert(2, ['end', round(b[0], 6), round(b[1], 6)])
            out.append(seg)
            after += 1
    # put the tracks back where the segments were
    i = next(j for j, x in enumerate(keep) if isinstance(x, list) and x[0] in ('via', 'zone', 'embedded_fonts')) \
        if any(isinstance(x, list) and x[0] in ('via', 'zone', 'embedded_fonts') for x in keep) else len(keep)
    doc2 = keep[:i] + out + keep[i:]
    open(dst, 'w').write(dumps(doc2) + '\n')
    print('clean_tracks: %d segments -> %d (%d duplicates dropped, %d plane-layer tracks dropped, %d jogs straightened), %.2f mm of dead-end copper cut' % (before, after, ndup, nplane, njog, cut))


if __name__ == '__main__':
    main()
