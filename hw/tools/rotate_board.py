#!/usr/bin/env python3
"""Turn a finished board 90 degrees clockwise (as seen from the top), rigidly.

  rotate_board.py in.kicad_pcb out.kicad_pcb

The board was laid out from the parts-catalogue drawing as printed, which
is the #53560-A turned 90 degrees anticlockwise. In its true orientation
the board is wider than high: P403 on the left edge (pin 10 at the top),
P401 then P402 along the bottom, SW-1..3 / LEDs along the top.

Every footprint, track, via, zone and Edge.Cuts item turns about the
board centre, then the board moves so its top-left corner is back at
(X0, Y0). Copper is unchanged relative to itself (90 degree turns and
whole-mm moves are exact in nm). The board-level silk texts (loom names,
board label) are dropped first: finish_pcb.py lays the silk out again for
the new orientation.
"""
import re
import sys
import tempfile
import pcbnew
from placement import X0, Y0, W, H


def strip_gr_text(src):
    """drop every top-level (gr_text ...) block"""
    out, i = [], 0
    for m in re.finditer(r'^\t\(gr_text ', src, re.M):
        if m.start() < i:
            continue
        depth, j = 0, m.start() + 1
        while True:
            c = src[j]
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    break
            elif c == '"':
                j += 1
                while src[j] != '"':
                    j += 2 if src[j] == '\\' else 1
            j += 1
        end = src.index('\n', j) + 1
        out.append(src[i:m.start()])
        i = end
    out.append(src[i:])
    return ''.join(out)


def main():
    src = open(sys.argv[1]).read()
    with tempfile.NamedTemporaryFile('w', suffix='.kicad_pcb', delete=False) as tf:
        tf.write(strip_gr_text(src))
    b = pcbnew.LoadBoard(tf.name)
    mm = pcbnew.FromMM
    c = pcbnew.VECTOR2I(mm(X0 + W / 2), mm(Y0 + H / 2))
    cw = pcbnew.EDA_ANGLE(-90, pcbnew.DEGREES_T)        # KiCad: positive = anticlockwise on screen
    # after the turn the board is H wide, W high, still centred on c
    shift = pcbnew.VECTOR2I(mm(X0 - (X0 + W / 2 - H / 2)), mm(Y0 - (Y0 + H / 2 - W / 2)))
    items = list(b.GetFootprints()) + list(b.Zones()) + list(b.GetDrawings())
    items += [b.Tracks()[i] for i in range(len(b.Tracks()))]
    for it in items:
        it.Rotate(c, cw)
        it.Move(shift)
    pcbnew.SaveBoard(sys.argv[2], b, True)
    bb = b.GetBoardEdgesBoundingBox()
    print('outline now %.2f x %.2f mm at (%.2f, %.2f)' % (pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight()),
                                                         pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())))
    for r in ('J4', 'J2', 'J3', 'J7', 'U2'):
        p = b.FindFootprintByReference(r).GetPosition()
        print('  %s at (%.2f, %.2f)' % (r, pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)))


if __name__ == '__main__':
    main()
