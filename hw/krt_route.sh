#!/usr/bin/env bash
# Route the jukebox board with KiCadRoutingTools (MIT, ~/tools/KiCadRoutingTools).
#
#   ./krt_route.sh [in.kicad_pcb [out.kicad_pcb]]     (default jukebox.kicad_pcb -> build/krt_routed.kicad_pcb)
#
# Never overwrites its input. Recipe from sonar-fpga/topside/pcb/krt_route.sh without the HV phases:
#   1 signals   every net except GND / +9V; supply nets 0.4-0.6 mm (filament 0.6)
#   2 planes    route_planes: In1.Cu GND, In2.Cu +9V, then weld the pads to them. Planes go LAST.
#   2b tidy     tools/clean_tracks.py drops duplicate runs, merges 0.05 mm fragments, cuts spikes
#   3 corners   tools/miter_corners.py chamfers 90 degree corners
#   4 checks    tools/check_routing.py (vias on pads, visible sharp corners)
# --same-net-pad-clearance 0.15 on every call keeps vias off pads; --escalation off keeps
# tracks >= 0.15 mm and vias at 0.6/0.3 mm.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
KRT=${KRT:-$HOME/tools/KiCadRoutingTools}
PY=${KRT_PY:-$HOME/tools/krt-venv/bin/python}
IN=$(realpath "${1:-$HERE/jukebox.kicad_pcb}")
OUT=${2:-$HERE/build/krt_routed.kicad_pcb}
mkdir -p "$(dirname "$OUT")"; OUT=$(realpath "$OUT")
W=${KRT_WORK:-$HERE/build/krt}
rm -rf "$W"; mkdir -p "$W"
cp "$IN" "$W/in.kicad_pcb"; cp "$HERE/jukebox.kicad_pro" "$W/in.kicad_pro"
cd "$W"
R="nice -n 19 $PY $KRT/py_router/route.py"
COMMON="--no-bga-zones --clearance 0.2 --track-width 0.2 --via-size 0.6 --via-drill 0.3 --layers F.Cu In1.Cu In2.Cu B.Cu --layer-costs 1.0 3.0 3.0 1.5 --grid-step 0.05 --escalation off --same-net-pad-clearance 0.15"
summary() { grep -E "Single-ended|Multi-point:" "$1" | tail -2 | sed 's/^ */    /' || true; }

echo "1/4 signals"; $R in.kicad_pcb p1.kicad_pcb --nets '*' '!GND' '!+9V' $COMMON --ordering inside_out \
    --power-nets '*V96' '*V96B' '*VMAINS' '*+3V3' '*VNEG21' '*FIL_A' '*FIL_B' '*S705_2' '*S705_7' \
    --power-nets-widths 0.5 0.4 0.4 0.4 0.3 0.6 0.6 0.6 0.6 > p1.log 2>&1; summary p1.log
echo "2/4 planes"; nice -n 19 $PY $KRT/py_router/route_planes.py p1.kicad_pcb p2a.kicad_pcb --nets GND +9V \
    --plane-layers In1.Cu In2.Cu --clearance 0.2 --track-width 0.2 --via-size 0.6 --via-drill 0.3 \
    --same-net-pad-clearance 0.15 > p2a.log 2>&1
$R p2a.kicad_pcb p2.kicad_pcb --nets GND +9V $COMMON --power-nets +9V GND --power-nets-widths 0.3 0.3 > p2.log 2>&1
summary p2.log
echo "   tidy (duplicates, 0.05 mm fragments, spikes)"; python3 "$HERE/tools/clean_tracks.py" p2.kicad_pcb "$OUT" 2>&1 | grep -v "assert\|Debug" | sed 's/^/    /'
echo "3/4 chamfer corners"; python3 "$HERE/tools/miter_corners.py" "$OUT" "$OUT" 2>&1 | grep -v "assert\|Debug" | sed 's/^/    /'
echo "4/4 checks"; python3 "$HERE/tools/check_routing.py" "$OUT" 2>&1 | grep -v "assert\|Debug" | sed 's/^/    /' || true
python3 "$HERE/tools/track_audit.py" "$OUT" 2>&1 | grep -v "assert\|Debug" | sed 's/^/    /'
echo "wrote $OUT"
