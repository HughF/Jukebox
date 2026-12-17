#!/bin/sh
# grade.sh <board.kicad_pcb> : DRC (refilled, project rules copied beside the board) summary
B=$1; cp "$(dirname "$0")/../jukebox.kicad_pro" "${B%.kicad_pcb}.kicad_pro"
kicad-cli pcb drc --refill-zones --severity-all --format json -o "${B%.kicad_pcb}_drc.json" "$B" >/dev/null 2>&1
python3 - "${B%.kicad_pcb}_drc.json" <<'PY'
import json, sys, collections
d = json.load(open(sys.argv[1]))
print(dict(collections.Counter(v['type'] for v in d['violations'])))
print('unconnected', len(d['unconnected_items']))
for u in d['unconnected_items']:
    print('  ', [(i['description'][:45], i['pos']['x'], i['pos']['y']) for i in u['items']])
for v in d['violations']:
    if not v['type'].startswith('silk'):
        print(v['type'], v['description'][:60], [(i['description'][:40], i['pos']['x'], i['pos']['y']) for i in v['items']])
PY
