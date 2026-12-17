#!/usr/bin/env python3
"""Replace every track and via of one net with a hand-drawn polyline.

  replace_net_route.py in.kicad_pcb out.kicad_pcb NET LAYER WIDTH x1,y1 x2,y2 ...
  replace_net_route.py in.kicad_pcb out.kicad_pcb NET          (just strip the net's copper)

A lone '|' among the points starts a new chain (for T-junctions).

Works on the file text (pcbnew Remove() segfaults on this KiCad build).
Coordinates in mm, board frame. Grade the result with DRC afterwards.
"""
import re
import sys
import uuid


def main():
    src, dst, net = sys.argv[1:4]
    layer, width = (sys.argv[4:6] + [None, None])[:2]
    chains, cur = [], []
    for p in sys.argv[6:]:
        if p == '|':
            chains.append(cur)
            cur = []
        else:
            cur.append(tuple(float(v) for v in p.split(',')))
    chains.append(cur)
    s = open(src).read()
    out, i, dropped = [], 0, 0
    pat = re.compile(r'\n\t\((segment|arc|via)\b')
    while True:
        m = pat.search(s, i)
        if not m:
            out.append(s[i:])
            break
        start = m.start()
        depth, j = 0, m.start() + 2
        while True:                       # find the matching close paren
            c = s[j]
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    break
            j += 1
        block = s[start:j + 1]
        out.append(s[i:start])
        if re.search(r'\(net "%s"\)' % re.escape(net), block):
            dropped += 1
        else:
            out.append(block)
        i = j + 1
    s = ''.join(out)
    segs = ''.join(
        '\n\t(segment\n\t\t(start %.4f %.4f)\n\t\t(end %.4f %.4f)\n\t\t(width %s)\n\t\t(layer "%s")\n'
        '\t\t(net "%s")\n\t\t(uuid "%s")\n\t)' % (a[0], a[1], b[0], b[1], width, layer, net, uuid.uuid4())
        for pts in chains for a, b in zip(pts, pts[1:]))
    k = s.rstrip().rfind(')')
    s = s[:k] + segs.lstrip('\n').join(['\n', '\n']) + s[k:]
    open(dst, 'w').write(s)
    print('%s: dropped %d items, drew %d segments' % (net, dropped, sum(max(0, len(c) - 1) for c in chains)))


if __name__ == '__main__':
    main()
