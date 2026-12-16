#!/usr/bin/env python3
"""Hand-fix worksheet: every DRC violation of a board with coordinates and a zoomed picture.

  make_worksheet.py board.kicad_pcb out.html [out.pdf]

Runs KiCad DRC (zones refilled) with the project's rules, renders a crop around each violation
(zone pours removed so the copper is visible, numbered markers on the offending items) and writes a
self-contained HTML page; with a third argument it is also printed to PDF with headless Chrome.
Coordinates are the ones KiCad shows for the board (mm, y down).
"""
import base64, html, json, os, re, shutil, subprocess, sys, tempfile
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
COSMETIC = {'silk_overlap', 'silk_over_copper', 'lib_footprint_issues', 'lib_footprint_mismatch'}
HINT = {
    'clearance': 'Move one of the two items, or reroute it, until the gap reaches the required clearance.',
    'unconnected_items': 'Draw the missing track, or move parts so it can be routed.',
    'starved_thermal': 'The GND pour reaches this pad through too few spokes. Widen the neck or add a GND track/via beside the pad.',
    'via_dangling': 'Delete this via, or connect a track to it on both layers.',
    'sharp_corner': 'Replace the 90 degree bend with two 45 degree bends (or a short diagonal).',
    'via_in_pad': 'Move the via off the pad and hang it on a short track.',
}


def run(cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def collect(board, work):
    d = os.path.join(work, 'drc')
    os.makedirs(d)
    shutil.copy(board, d + '/b.kicad_pcb')
    base = os.path.splitext(board)[0]
    for e in ('kicad_pro', 'kicad_dru'):
        src = base + '.' + e
        if not os.path.exists(src):
            src = os.path.join(HERE, 'jukebox.' + e)
        shutil.copy(src, d + '/b.' + e)
    run(['kicad-cli', 'pcb', 'drc', '--refill-zones', '--severity-all', '--format', 'json', '-o', d + '/d.json', d + '/b.kicad_pcb'])
    j = json.load(open(d + '/d.json'))
    items, cosmetic = [], {}
    for v in j['violations'] + j.get('unconnected_items', []):
        t = v['type']
        if t in COSMETIC:
            cosmetic.setdefault(t, []).append(v)
            continue
        items.append(dict(type=t, text=v['description'], sev=v.get('severity', ''),
                          pts=[(i['pos']['x'], i['pos']['y'], i['description']) for i in v['items']],
                          uuids=[i.get('uuid') for i in v['items']]))
    chk = run([sys.executable, os.path.join(HERE, 'check_routing.py'), board]).stdout
    for m in re.finditer(r'^\s+(\S+) (\S+) at \(([-\d.]+), ([-\d.]+)\) turn (\d+)', chk, re.M):
        items.append(dict(type='sharp_corner', text='%d degree corner on %s (%s)' % (int(m.group(5)), m.group(1), m.group(2)),
                          sev='', pts=[(float(m.group(3)), float(m.group(4)), '%s track on %s' % (m.group(1), m.group(2)))]))
    for m in re.finditer(r'^\s+(\S+) \[([^\]]*)\] at \(([-\d.]+), ([-\d.]+)\)', chk, re.M):
        items.append(dict(type='via_in_pad', text='via on pad %s (net %s)' % (m.group(1), m.group(2)),
                          sev='', pts=[(float(m.group(3)), float(m.group(4)), 'via on pad ' + m.group(1))]))
    return items, cosmetic


def geometry(board):
    """uuid -> list of (x, y) points describing the item: a track's two ends, a via / pad centre (mm)"""
    b = pcbnew.LoadBoard(board)
    g = {}
    for i in range(len(b.Tracks())):
        t = b.Tracks()[i]
        if t.GetClass() == 'PCB_TRACK':
            g[t.m_Uuid.AsString()] = [(pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)),
                                      (pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y))]
        else:
            g[t.m_Uuid.AsString()] = [(pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y))]
    for f in b.GetFootprints():
        for p in f.Pads():
            g[p.m_Uuid.AsString()] = [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y))]
    return g


def closest(a, b):
    """closest pair of points between two point-or-segment items; -> (pa, pb)"""
    def seg_pt(p, q, r):
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = dx * dx + dy * dy
        t = 0 if L == 0 else max(0, min(1, ((r[0] - p[0]) * dx + (r[1] - p[1]) * dy) / L))
        return (p[0] + t * dx, p[1] + t * dy)
    best = None
    def consider(pa, pb):
        nonlocal best
        d = (pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2
        if best is None or d < best[0]:
            best = (d, pa, pb)
    for pa in a:                                  # each end/centre of A against B, and the reverse
        consider(pa, seg_pt(b[0], b[-1], pa))
    for pb in b:
        consider(seg_pt(a[0], a[-1], pb), pb)
    return best[1], best[2]


def render_base(board, work):
    """-> svg path, (x0, y0) of its origin in board mm. Pours removed so tracks show."""
    b = pcbnew.LoadBoard(board)
    for z in [b.Zones()[i] for i in range(len(b.Zones()))]:
        z.UnFill()                                # hides the pours; pcbnew's Remove() segfaults
    p = work + '/render.kicad_pcb'
    pcbnew.SaveBoard(p, b, True)
    bb = b.GetBoardEdgesBoundingBox()
    out = work + '/render.svg'
    run(['kicad-cli', 'pcb', 'export', 'svg', '--layers', 'F.Cu,In1.Cu,In2.Cu,B.Cu,Edge.Cuts,F.Silkscreen',
         '--page-size-mode', '2', '--exclude-drawing-sheet', '-o', out, p])
    s = open(out).read()
    vb = [float(x) for x in re.search(r'viewBox="([^"]+)"', s).group(1).split()]
    return out, (pcbnew.ToMM(bb.GetX()) - vb[0], pcbnew.ToMM(bb.GetY()) - vb[1]), (vb[2], vb[3])


def crop_png(svg, origin, n, pts, width_px, work, name, full=None):
    ox, oy = origin
    s = open(svg).read()
    if full:
        x0, y0, w, h = full
    else:
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        w = max(max(xs) - min(xs) + 8, 13.0)
        h = w * 0.75
        if max(ys) - min(ys) + 6 > h:
            h = max(ys) - min(ys) + 6
            w = h / 0.75
        x0, y0 = cx - w / 2, cy - h / 2
    mk = ''
    for k, (x, y, _) in enumerate(pts):
        r = 0.35 if not full else 1.6
        mk += ('<circle cx="%.3f" cy="%.3f" r="%.2f" fill="none" stroke="#ffff00" stroke-width="%.2f"/>'
               '<circle cx="%.3f" cy="%.3f" r="%.2f" fill="none" stroke="#000" stroke-width="%.2f" stroke-dasharray="0.15 0.15"/>'
               % (x - ox, y - oy, r, r * 0.22, x - ox, y - oy, r, r * 0.08))
        if full:
            mk += '<text x="%.2f" y="%.2f" font-size="3" fill="#ffff00" stroke="#000" stroke-width="0.2">%d</text>' % (x - ox + 2, y - oy - 2, n)
    s = re.sub(r'viewBox="[^"]+"', 'viewBox="%.3f %.3f %.3f %.3f"' % (x0 - ox, y0 - oy, w, h), s, count=1)
    s = re.sub(r'width="[^"]+mm" height="[^"]+mm"', 'width="%d" height="%d"' % (width_px, int(width_px * h / w)), s, count=1)
    s = s.replace('</svg>', '<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" fill="none"/>%s</svg>' % (x0 - ox, y0 - oy, w, h, mk))
    s = s.replace('<svg', '<svg style="background:#101418"', 1)
    sp = '%s/%s.svg' % (work, name)
    open(sp, 'w').write(s)
    pp = '%s/%s.png' % (work, name)
    run(['rsvg-convert', '-b', '#101418', sp, '-o', pp])
    return base64.b64encode(open(pp, 'rb').read()).decode(), (x0, y0, w, h)


def main():
    board = os.path.abspath(sys.argv[1])
    out = os.path.abspath(sys.argv[2])
    pdf = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else None
    work = tempfile.mkdtemp(prefix='ws_')
    items, cosmetic = collect(board, work)
    order = {'unconnected_items': 0, 'via_in_pad': 1, 'clearance': 2, 'starved_thermal': 3, 'via_dangling': 4, 'sharp_corner': 5}
    items.sort(key=lambda it: (order.get(it['type'], 9), it['pts'][0][1], it['pts'][0][0]))
    geo = geometry(board)
    for it in items:
        it['at'] = None
        u = it.get('uuids') or []
        if len(u) >= 2 and u[0] in geo and u[1] in geo:
            pa, pb = closest(geo[u[0]], geo[u[1]])
            it['at'] = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
    svg, origin, size = render_base(board, work)
    b = pcbnew.LoadBoard(board)
    bb = b.GetBoardEdgesBoundingBox()
    full = (pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()), pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight()))
    for n, it in enumerate(items, 1):
        it['n'] = n
    # overview: draw numbers by hand
    s = open(svg).read()
    ox, oy = origin
    mk = ''
    for it in items:
        ax, ay = it['at'] or it['pts'][0][:2]
        x, y = ax - ox, ay - oy
        mk += ('<circle cx="%.2f" cy="%.2f" r="2.2" fill="none" stroke="#ffff00" stroke-width="0.4"/>'
               '<text x="%.2f" y="%.2f" font-size="3.4" fill="#ffff00" stroke="#000" stroke-width="0.15">%d</text>' % (x, y, x + 2.6, y - 1.8, it['n']))
    s = re.sub(r'viewBox="[^"]+"', 'viewBox="%.2f %.2f %.2f %.2f"' % (full[0] - ox + 40, full[1] - oy + 40, full[2] - 40, full[3] - 40), s, count=1)
    s = re.sub(r'width="[^"]+mm" height="[^"]+mm"', 'width="1400" height="%d"' % (1400 * (full[3] - 40) / (full[2] - 40)), s, count=1)
    s = s.replace('</svg>', mk + '</svg>')
    open(work + '/ov.svg', 'w').write(s)
    run(['rsvg-convert', '-b', '#101418', work + '/ov.svg', '-o', work + '/ov.png'])
    ov_b64 = base64.b64encode(open(work + '/ov.png', 'rb').read()).decode()

    cards = []
    for it in items:
        focus = [(it['at'][0], it['at'][1], '')] if it['at'] else it['pts']
        img, (x0, y0, w, h) = crop_png(svg, origin, it['n'], focus, 900, work, 'v%d' % it['n'])
        rows = ('<tr><td><b>Clash point</b> (closest approach)</td><td class=c>%.2f, %.2f</td></tr>' % it['at'] if it['at'] else '') + ''.join('<tr><td>%s</td><td class=c>%.2f, %.2f</td></tr>' % (html.escape(d), x, y) for x, y, d in it['pts'])
        cards.append(
            '<section class=card><h2><span class=chk></span>%d. %s</h2><p class=what>%s</p>'
            '<img src="data:image/png;base64,%s"><p class=cap>View %.1f x %.1f mm centred at %.1f, %.1f. The yellow ring marks the clash point.</p>'
            '<table><tr><th>Item</th><th>x, y (mm)</th></tr>%s</table><p class=fix><b>Fix:</b> %s</p></section>'
            % (it['n'], it['type'].replace('_', ' '), html.escape(it['text']), img, w, h, x0 + w / 2, y0 + h / 2, rows,
               HINT.get(it['type'], '')))
    cos = ''.join('<tr><td>%s</td><td class=c>%d</td></tr>' % (t.replace('_', ' '), len(v)) for t, v in sorted(cosmetic.items()))
    summary = {}
    for it in items:
        summary[it['type']] = summary.get(it['type'], 0) + 1
    sm = ''.join('<tr><td>%s</td><td class=c>%d</td></tr>' % (t.replace('_', ' '), n) for t, n in summary.items())
    idx = ''.join('<tr><td>%d</td><td>%s</td><td>%s</td><td class=c>%.2f, %.2f</td></tr>' % (
        it['n'], it['type'].replace('_', ' '), html.escape(it['text'][:90]), (it['at'] or it['pts'][0][:2])[0], (it['at'] or it['pts'][0][:2])[1]) for it in items)
    doc = ('<!doctype html><meta charset=utf-8><title>Topside board - hand-fix worksheet</title><style>'
           'body{font:13px/1.45 system-ui,sans-serif;margin:24px;color:#111;max-width:1000px}h1{font-size:22px}h2{font-size:16px;margin:0 0 4px}'
           'table{border-collapse:collapse;margin:6px 0}td,th{border:1px solid #bbb;padding:3px 8px;text-align:left;font-size:12px}'
           '.c{font-family:monospace;white-space:nowrap}img{max-width:100%%;border:1px solid #444}.card{break-inside:avoid;margin:18px 0;padding-bottom:6px;border-bottom:2px solid #ddd}'
           '.chk{display:inline-block;width:13px;height:13px;border:2px solid #333;margin-right:8px;vertical-align:-2px}.what{margin:2px 0 6px;color:#333}'
           '.cap{font-size:11px;color:#555;margin:2px 0}.fix{margin:6px 0}</style>'
           '<h1>Topside board: hand-fix worksheet</h1><p>Board: <code>%s</code>. DRC run with the project rules (<code>.kicad_dru</code>), zones refilled. '
           'Coordinates are the values KiCad shows (mm, origin at the sheet origin, y down). Pictures show copper with the pours hidden: '
           'F.Cu red, In1.Cu green, B.Cu teal, silk and labels teal.</p>'
           '<h3>To fix (%d)</h3><table><tr><th>Type</th><th>Count</th></tr>%s</table>'
           '<h3>Cosmetic, ignore for now</h3><table><tr><th>Type</th><th>Count</th></tr>%s</table>'
           '<p>The 4 footprint mismatches are the intentional mounting-hole pad changes.</p>'
           '<h3>Overview</h3><img src="data:image/png;base64,%s"><h3>Index</h3><table><tr><th>#</th><th>Type</th><th>Detail</th><th>x, y</th></tr>%s</table>'
           '%s') % (html.escape(os.path.basename(board)), len(items), sm, cos, ov_b64, idx, ''.join(cards))
    open(out, 'w').write(doc)
    print('wrote', out, len(items), 'items')
    if pdf:
        run(['google-chrome-stable', '--headless=new', '--no-sandbox', '--disable-gpu', '--print-to-pdf=' + pdf, '--no-pdf-header-footer', 'file://' + out])
        print('wrote', pdf)
    shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()
