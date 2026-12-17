#!/usr/bin/env python3
"""Silkscreen finishing for a routed jukebox board.

  finish_pcb.py routed.kicad_pcb out.kicad_pcb

  - each top-side reference goes to the first candidate spot (around the
    part) whose box keeps 0.15 mm from pads, other texts and the board edge,
    and off every other part's courtyard; refs that fit nowhere are hidden
    (the assembly drawing still has them); a spot only counts if the part's
    own courtyard is the nearest one to the label, so no label reads as its
    neighbour's
  - bottom-side refs are hidden
  - loom names (P401, S705, ...) beside each connector, placed by the
    same rules as the refs
  - loom names with no spot beside their connector, and the board label,
    go to the free spot nearest a preferred point (grid search)
  - board label
  - zones filled before saving, and the unrouted count printed
"""
import sys
import pcbnew

mm, tomm = pcbnew.FromMM, pcbnew.ToMM
LOOMS = {'J2': 'P401', 'J3': 'P402', 'J4': 'P403', 'J5': 'S705 DISPLAY',
         'J6': 'S703 LAMPS', 'J7': 'S701 KEYBOARD', 'J8': 'P704 SYSTEM',
         'J1': 'SWD'}
# Board label: true orientation is wide (P403 left edge, P401/P402 bottom edge,
# as the catalogue drawing reads with "LOGIC BOARD 53560-A" upright); the label
# goes to the free spot nearest LABEL_NEAR (board-relative mm).
LABEL = ('JUKEBOX CH32 rev A', 'Rock-Ola 481: replaces #53560-A')
LABEL_NEAR = (60.0, 105.0)
LOOM_REACH = 20.0          # a loom name searched for further than this is dropped


def box(t):
    bb = t.GetBoundingBox()
    return (tomm(bb.GetLeft()), tomm(bb.GetTop()), tomm(bb.GetRight()), tomm(bb.GetBottom()))


def hit(a, b, gap):
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


def gapd(a, b):
    """distance between two boxes (0 if they overlap)"""
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return (dx * dx + dy * dy) ** 0.5


def text(board, s, x, y, size=0.8, layer=pcbnew.F_SilkS):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s)
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(0.12))
    t.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    board.Add(t)
    return t


def main():
    global X0, Y0, W, H
    b = pcbnew.LoadBoard(sys.argv[1])
    eb = b.GetBoardEdgesBoundingBox()
    X0, Y0, W, H = tomm(eb.GetLeft()), tomm(eb.GetTop()), tomm(eb.GetWidth()), tomm(eb.GetHeight())
    fps = list(b.GetFootprints())
    pads = []
    for f in fps:
        for p in f.Pads():
            if p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.F_Mask):
                bb = p.GetBoundingBox()
                pads.append((tomm(bb.GetLeft()), tomm(bb.GetTop()), tomm(bb.GetRight()), tomm(bb.GetBottom())))
    vias = []
    for i in range(len(b.Tracks())):
        t = b.Tracks()[i]
        if t.GetClass() == 'PCB_VIA':
            x, y, r = tomm(t.GetPosition().x), tomm(t.GetPosition().y), 0.3
            vias.append((x - r, y - r, x + r, y + r))
    court = {}
    for f in fps:
        c = f.GetCourtyard(pcbnew.F_CrtYd)
        if c.OutlineCount():
            bb = c.BBox()
            court[f.GetReference()] = (tomm(bb.GetLeft()), tomm(bb.GetTop()), tomm(bb.GetRight()), tomm(bb.GetBottom()))
    taken = []
    # footprint silk graphics (outlines, pin-1 marks): labels keep off them too.
    # Big closed shapes count by their edges only, so a label may sit inside an outline.
    for f in fps:
        for g in f.GraphicalItems():
            if g.GetLayer() != pcbnew.F_SilkS or g.GetClass() == 'PCB_TEXT':
                continue
            bb = box(g)
            if (bb[2] - bb[0]) * (bb[3] - bb[1]) < 4.0 or min(bb[2] - bb[0], bb[3] - bb[1]) < 0.3:
                taken.append(bb)
            else:
                w = 0.15
                taken += [(bb[0], bb[1], bb[2], bb[1] + w), (bb[0], bb[3] - w, bb[2], bb[3]),
                          (bb[0], bb[1], bb[0] + w, bb[3]), (bb[2] - w, bb[1], bb[2], bb[3])]

    def inside(r):
        return X0 + 0.3 <= r[0] and Y0 + 0.3 <= r[1] and r[2] <= X0 + W - 0.3 and r[3] <= Y0 + H - 0.3

    def search(texts, pref, reach=1e9):
        """move a stack of texts (offsets kept) to the free grid spot nearest pref"""
        p0 = texts[0].GetPosition()
        offs = [(tomm(t.GetPosition().x - p0.x), tomm(t.GetPosition().y - p0.y)) for t in texts]
        spots = []
        for i in range(int(W / 0.5)):
            for j in range(int(H / 0.5)):
                x, y = X0 + i * 0.5, Y0 + j * 0.5
                d = ((x - pref[0]) ** 2 + (y - pref[1]) ** 2) ** 0.5
                if d <= reach:
                    spots.append((d, x, y))
        for d, x, y in sorted(spots):
            boxes = []
            for t, (ox, oy) in zip(texts, offs):
                t.SetPosition(pcbnew.VECTOR2I(mm(x + ox), mm(y + oy)))
                boxes.append(box(t))
            if all(inside(r) for r in boxes) and not any(
                    hit(r, q, 0.2) for r in boxes for q in pads + vias + taken) and not any(
                    hit(r, q, 0.0) for r in boxes for q in court.values()):
                taken.extend(boxes)
                return True
        return False

    lines = []
    for k, s in enumerate(LABEL):
        lbl = text(b, s, 0, 2.2 * k, size=1.5)
        lbl.SetTextThickness(mm(0.22))
        lines.append(lbl)
    if not search(lines, (X0 + LABEL_NEAR[0], Y0 + LABEL_NEAR[1])):
        print('board label: no free spot')

    hidden = []
    items = []
    for f in fps:
        r = f.GetReference()
        if r in LOOMS:
            t = text(b, LOOMS[r], 0, 0, size=1.2)
            t.SetTextThickness(mm(0.18))
            items.append((r, t, True))
    # refs the owner needs on the board (jumpers to set, test points) go first
    key = lambda f: not f.GetReference().startswith(('JP', 'TP'))
    items += [(f.GetReference(), f.Reference(), False) for f in sorted(fps, key=key)]
    flipped = {f.GetReference() for f in fps if f.IsFlipped()}
    for name, ref, loom in items:
        if name in flipped or name.startswith('FID'):
            ref.SetVisible(False)
            continue
        ref.SetTextAngle(pcbnew.EDA_ANGLE(0, pcbnew.DEGREES_T))
        own = court.get(name, box(ref))
        cx, cy = (own[0] + own[2]) / 2, (own[1] + own[3]) / 2
        hw, hh = (own[2] - own[0]) / 2, (own[3] - own[1]) / 2
        cands = []
        wide = loom or name.startswith(('JP', 'TP'))
        for d in ((0.0, 0.3, 0.6, 1.0, 1.6, 2.4) if wide else (0.0, 0.3, 0.6, 1.0)):
            cands += [(cx, own[1] - 0.5 - d), (cx, own[3] + 0.5 + d), (own[0] - 0.4 - d - 0.6, cy),
                      (own[2] + 0.4 + d + 0.6, cy), (own[0] - 0.8 - d, own[1] - 0.5 - d),
                      (own[2] + 0.8 + d, own[1] - 0.5 - d), (own[0] - 0.8 - d, own[3] + 0.5 + d),
                      (own[2] + 0.8 + d, own[3] + 0.5 + d)]
        others = [v for k, v in court.items() if k != name]
        ok = False
        for x, y in cands:
            ref.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
            r = box(ref)
            if r[0] < X0 + 0.2 or r[1] < Y0 + 0.2 or r[2] > X0 + W - 0.2 or r[3] > Y0 + H - 0.2:
                continue
            if any(hit(r, q, 0.15) for q in pads + vias + taken):
                continue
            if any(hit(r, q, 0.0) for q in others):
                continue
            if not loom and any(gapd(r, q) <= gapd(r, own) + 0.1 for q in others):
                continue                          # would read as a neighbour's label
            ok = True
            break
        if ok:
            taken.append(box(ref))
        elif loom and search([ref], (cx, cy), LOOM_REACH):
            pass
        elif loom:
            ref.SetVisible(False)
            hidden.append(LOOMS[name])
        else:
            ref.SetVisible(False)
            hidden.append(name)
    # Save with the planes filled: GND / +3V3 pads only reach their nets through
    # In1 / In2, so an unfilled board shows them all as unrouted in pcbnew.
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.BuildConnectivity()
    left = b.GetConnectivity().GetUnconnectedCount(True)
    pcbnew.SaveBoard(sys.argv[2], b, True)
    print('unrouted after zone fill:', left)
    print('silk: hidden refs (no room):', ' '.join(hidden) or 'none')


if __name__ == '__main__':
    main()
