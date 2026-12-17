#!/bin/sh
# render_zoom.sh <board> <out.png> x y w h [layers] : PNG of a board window (mm, board frame)
B=$1; O=$2; X=$3; Y=$4; WW=$5; HH=$6; L=${7:-F.Cu,B.Cu,In1.Cu,In2.Cu,F.SilkS,F.Fab,Edge.Cuts}
T=$(mktemp -d)
kicad-cli pcb export svg --mode-single --exclude-drawing-sheet -l "$L" -o "$T/b.svg" "$B" >/dev/null 2>&1
python3 - "$T/b.svg" "$X" "$Y" "$WW" "$HH" <<'PY'
import sys, re
f, x, y, w, h = sys.argv[1], *map(float, sys.argv[2:])
s = open(f).read()
s = re.sub(r'viewBox="[^"]*"', 'viewBox="%g %g %g %g"' % (x, y, w, h), s, count=1)
s = re.sub(r'width="[^"]*"', 'width="%d"' % 1800, s, count=1)
s = re.sub(r'height="[^"]*"', 'height="%d"' % int(1800 * h / w), s, count=1)
open(f, 'w').write(s)
PY
rsvg-convert -b white "$T/b.svg" -o "$O"; rm -rf "$T"
