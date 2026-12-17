#!/usr/bin/env python3
"""Create jukebox.kicad_pcb from the schematic netlist + placement.py.

  ** One-shot: it OVERWRITES the board, tracks included. Close KiCad first,
  ** and don't re-run once the layout has been edited in pcbnew.

  - 4-layer stack-up from board_template.kicad_pcb (JLC04161H-7628, 1.6 mm)
  - #53560-A outline estimate 127 x 150 mm on Edge.Cuts
  - footprints from build/jukebox.net, linked to their symbols so DRC
    --schematic-parity passes; pad nets from the netlist
  - In1.Cu GND plane, In2.Cu +9V plane

Usage (from hw/):  make netlist && python3 build_pcb.py
"""
import os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import pcbnew
from sexp import parse, find, findall
from placement import P, X0, Y0, W, H, ISLAND_3V3
PREWIRE, PREVIAS = [], []
old = lambda x, y: (x, y)

PCB = os.path.join(HERE, 'jukebox.kicad_pcb')
NET = os.path.join(HERE, 'build', 'jukebox.net')
FPROOT = os.path.expanduser('~/.local/share/kicad/8.0/footprints/kicad-footprints')
mm = pcbnew.FromMM


def libdir(lib):
    if lib == 'jukebox':
        return os.path.join(HERE, 'lib', 'jukebox.pretty')
    return os.path.join(FPROOT, lib + '.pretty')


def flip(fp):
    try:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
    except (AttributeError, TypeError):
        fp.Flip(fp.GetPosition(), False)


def main():
    netl = parse(open(NET).read())
    shutil.copy(os.path.join(HERE, 'board_template.kicad_pcb'), PCB)
    board = pcbnew.LoadBoard(PCB)
    board.SetCopperLayerCount(4)

    nets, pinnet = {}, {}
    for n in findall(find(netl, 'nets'), 'net'):
        name = str(find(n, 'name')[1])
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name.split('/')[-1]] = ni
        for nd in findall(n, 'node'):
            pinnet[(str(find(nd, 'ref')[1]), str(find(nd, 'pin')[1]))] = ni

    missing = []
    for c in findall(find(netl, 'components'), 'comp'):
        ref = str(find(c, 'ref')[1])
        lib, name = str(find(c, 'footprint')[1]).split(':')
        fp = pcbnew.FootprintLoad(libdir(lib), name)
        if fp is None:
            raise SystemExit('footprint not found: %s:%s' % (lib, name))
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(str(find(c, 'value')[1]))
        sp = find(c, 'sheetpath')
        fp.SetPath(pcbnew.KIID_PATH(str(find(sp, 'tstamps')[1]) + str(find(c, 'tstamps')[1])))
        fp.SetSheetname(str(find(sp, 'names')[1]).strip('/'))
        for pr in findall(c, 'property'):
            if str(pr[1][1]) == 'Sheetfile':
                fp.SetSheetfile(str(pr[2][1]))
        for fld in findall(find(c, 'fields') or [], 'field'):
            k = str(find(fld, 'name')[1])
            v = str(fld[-1]) if not isinstance(fld[-1], list) else ''
            if k == 'Datasheet':
                fp.GetField(pcbnew.FIELD_T_DATASHEET).SetText(v)
            elif k == 'Description':
                fp.GetField(pcbnew.FIELD_T_DESCRIPTION).SetText(v)
            elif k != 'Footprint':
                fp.SetField(k, v)
                if fp.HasField(k):
                    fp.GetField(k).SetVisible(False)
        if ref in P:
            x, y, rot, side = P[ref]
        else:
            missing.append(ref)
            x, y, rot, side = X0 + W + 5, Y0 + 3 * len(missing), 0, 'F'
        if ref.startswith(('FID', 'TP', 'J', 'H')):
            fp.SetExcludedFromBOM(True)          # the symbols are in_bom no
        if ref.startswith(('TP', 'J', 'H')):
            fp.SetExcludedFromPosFiles(True)     # bare copper: nothing to place
        board.Add(fp)
        fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        fp.SetOrientationDegrees(rot)
        if side == 'B':
            flip(fp)
        for pad in fp.Pads():
            ni = pinnet.get((ref, pad.GetNumber()))
            if ni is not None:
                pad.SetNet(ni)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        fp.Reference().SetTextThickness(mm(0.12))
        fp.Value().SetVisible(False)
    if missing:
        print('NOT PLACED:', ' '.join(missing))

    pts = [(X0, Y0), (X0 + W, Y0), (X0 + W, Y0 + H), (X0, Y0 + H)]
    for i in range(4):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        s.SetStart(pcbnew.VECTOR2I(mm(pts[i][0]), mm(pts[i][1])))
        s.SetEnd(pcbnew.VECTOR2I(mm(pts[(i + 1) % 4][0]), mm(pts[(i + 1) % 4][1])))
        board.Add(s)

    for layer, net in ((pcbnew.In1_Cu, 'GND'), (pcbnew.In2_Cu, '+9V')):
        z = pcbnew.ZONE(board)
        z.SetLayer(layer)
        z.SetNet(nets[net])
        z.SetZoneName('plane_' + net.strip('+'))
        ol = z.Outline()
        ol.NewOutline()
        m = 0.3
        for (x, y) in ((X0 + m, Y0 + m), (X0 + W - m, Y0 + m), (X0 + W - m, Y0 + H - m), (X0 + m, Y0 + H - m)):
            ol.Append(mm(x), mm(y))
        z.SetLocalClearance(mm(0.25))
        z.SetMinThickness(mm(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.25))
        z.SetThermalReliefSpokeWidth(mm(0.3))
        board.Add(z)
    # +3V3 island in the In2 plane under the CH32: each 3V3 pin (VBAT 1, VDDA 9, VDD 24/36/48)
    # drops a via to it instead of a track crossing U2's fan-out. No +9V pad sits inside it.
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.In2_Cu)
    z.SetNet(nets['+3V3'])
    z.SetZoneName('island_3V3')
    z.SetAssignedPriority(1)
    ol = z.Outline()
    ol.NewOutline()
    for (x, y) in ISLAND_3V3:
        ol.Append(mm(X0 + x), mm(Y0 + y))
    z.SetLocalClearance(mm(0.25))
    z.SetMinThickness(mm(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.25))
    z.SetThermalReliefSpokeWidth(mm(0.3))
    board.Add(z)

    # Keep-outs under IC bodies (KRT honours KiCad keep-out rule areas). Empty on this
    # board: a keep-out under U2 left no room for the VSS/VDD pin stubs and plane vias
    # inside the pad ring, and 7 nets stayed open until it was lifted (hw/README.md).
    BODY_KEEPOUT = ()
    for fp in board.GetFootprints():
        if fp.GetReference() not in BODY_KEEPOUT:
            continue
        fab = [g for g in fp.GraphicalItems() if g.GetLayer() == pcbnew.F_Fab]
        bb = fab[0].GetBoundingBox()
        for g in fab[1:]:
            bb.Merge(g.GetBoundingBox())
        bb.Inflate(-mm(0.1))
        ra = pcbnew.ZONE(board)
        ra.SetIsRuleArea(True)
        ra.SetZoneName('BODY_' + fp.GetReference())
        ra.SetLayer(pcbnew.F_Cu)
        ra.SetDoNotAllowTracks(True)
        ra.SetDoNotAllowVias(True)
        ra.SetDoNotAllowPads(False)
        ra.SetDoNotAllowZoneFills(False)
        ra.SetDoNotAllowFootprints(False)
        ol = ra.Outline()
        ol.NewOutline()
        for x, y in ((bb.GetLeft(), bb.GetTop()), (bb.GetRight(), bb.GetTop()),
                     (bb.GetRight(), bb.GetBottom()), (bb.GetLeft(), bb.GetBottom())):
            ol.Append(x, y)
        board.Add(ra)

    # fixed pre-routes (placement.PREWIRE / PREVIAS); the router keeps them
    for net, layer, pts in PREWIRE:
        for a, b in zip(pts, pts[1:]):
            tr = pcbnew.PCB_TRACK(board)
            tr.SetStart(pcbnew.VECTOR2I(mm(old(*a)[0]), mm(old(*a)[1])))
            tr.SetEnd(pcbnew.VECTOR2I(mm(old(*b)[0]), mm(old(*b)[1])))
            tr.SetWidth(mm(0.2))
            tr.SetLayer(board.GetLayerID(layer))
            tr.SetNet(nets[net])
            board.Add(tr)
    for net, pt in PREVIAS:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(mm(old(*pt)[0]), mm(old(*pt)[1])))
        v.SetWidth(mm(0.6))
        v.SetDrill(mm(0.3))
        v.SetNet(nets[net])
        board.Add(v)

    pcbnew.SaveBoard(PCB, board, True)
    print('board written: %d footprints' % len(board.GetFootprints()))


if __name__ == '__main__':
    main()
