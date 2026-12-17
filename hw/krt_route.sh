#!/usr/bin/env bash
# Route the jukebox board with KiCadRoutingTools (MIT, ~/tools/KiCadRoutingTools).
#
#   ./krt_route.sh [in.kicad_pcb [out.kicad_pcb]]     (default jukebox.kicad_pcb -> build/krt_routed.kicad_pcb)
#
# Never overwrites its input. Recipe from sonar-fpga/topside/pcb/krt_route.sh without the HV phases:
#   1 signals   every net except GND / +9V / +3V3 (3V3 has an In2 island under U2, welded with the planes); supply nets 0.4-0.6 mm (filament 0.6)
#   1b repair   signals still open: 0.025 mm grid, all four layers at equal cost
#   2 planes    route_planes: In1.Cu GND, In2.Cu +9V, then weld the pads to them. Planes go LAST.
#               The weld runs with KRT's improvement gate off: on this board it otherwise throws
#               away a fully welded plane because the weld lifted 2-3 signals near U2
#   2b repair   re-join any signal the weld lifted (same settings as 1b)
#   2b tidy     tools/clean_tracks.py drops duplicate runs, merges 0.05 mm fragments, cuts spikes
#   3 corners   tools/miter_corners.py chamfers 90 degree corners
#   4 checks    tools/check_routing.py (vias on pads, visible sharp corners)
# --same-net-pad-clearance 0.15 on every call keeps vias off pads; --escalation off keeps
# tracks >= 0.15 mm and vias at 0.6/0.3 mm. Signals are 0.15 mm track / 0.15 mm space (the
# Default netclass): at 0.2 / 0.2 the router could not fan out U2's 0.5 mm pitch with a signal
# on nearly every pin. Largest potential difference on the board is 30 V (+9 V vs -21 V), for
# which IPC-2221B B2 asks 0.1 mm.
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
COMMON="--no-bga-zones --clearance 0.15 --track-width 0.15 --via-size 0.6 --via-drill 0.3 --layers F.Cu In1.Cu In2.Cu B.Cu --layer-costs 1.0 3.0 3.0 1.5 --grid-step 0.05 --escalation off --same-net-pad-clearance 0.15"
summary() { grep -E "Single-ended|Multi-point:" "$1" | tail -2 | sed 's/^ */    /' || true; }

echo "1/4 signals"; $R in.kicad_pcb p1.kicad_pcb --nets '*' '!GND' '!+9V' '!+3V3' $COMMON --ordering inside_out \
    --power-nets '*V96' '*V96B' '*VMAINS' '*VNEG21' '*FIL_A' '*FIL_B' '*S705_2' '*S705_7' \
    --power-nets-widths 0.5 0.4 0.4 0.3 0.6 0.6 0.6 0.6 > p1.log 2>&1; summary p1.log
REPAIR="--no-bga-zones --clearance 0.15 --track-width 0.15 --via-size 0.6 --via-drill 0.3 --layers F.Cu In1.Cu In2.Cu B.Cu --layer-costs 1.0 1.0 1.0 1.0 --grid-step 0.025 --escalation off --same-net-pad-clearance 0.15"
echo "1b repair"; $R p1.kicad_pcb p1b.kicad_pcb --nets '*' '!GND' '!+9V' '!+3V3' $REPAIR \
    --power-nets '*V96' '*V96B' '*VMAINS' '*VNEG21' '*FIL_A' '*FIL_B' '*S705_2' '*S705_7' \
    --power-nets-widths 0.5 0.4 0.4 0.3 0.6 0.6 0.6 0.6 > p1b.log 2>&1; summary p1b.log
echo "2/4 planes"; nice -n 19 $PY $KRT/py_router/route_planes.py p1b.kicad_pcb p2a.kicad_pcb --nets GND +9V \
    --plane-layers In1.Cu In2.Cu --clearance 0.2 --track-width 0.2 --via-size 0.6 --via-drill 0.3 \
    --same-net-pad-clearance 0.15 --skip-existing-zones > p2a.log 2>&1
KICAD_IMPROVEMENT_GATE=0 $R p2a.kicad_pcb p2w.kicad_pcb --nets GND +9V +3V3 $COMMON --max-ripup 0 --power-nets +9V GND +3V3 --power-nets-widths 0.3 0.3 0.3 > p2w.log 2>&1
summary p2w.log
echo "2b repair"; $R p2w.kicad_pcb p2.kicad_pcb --nets '*' '!GND' '!+9V' '!+3V3' $REPAIR \
    --power-nets '*V96' '*V96B' '*VMAINS' '*VNEG21' '*FIL_A' '*FIL_B' '*S705_2' '*S705_7' \
    --power-nets-widths 0.5 0.4 0.4 0.3 0.6 0.6 0.6 0.6 > p2.log 2>&1; summary p2.log
echo "   tidy (duplicates, 0.05 mm fragments, spikes)"; python3 "$HERE/tools/clean_tracks.py" p2.kicad_pcb "$OUT" 2>&1 | grep -v "assert\|Debug" | sed 's/^/    /'
echo "3/4 chamfer corners"; python3 "$HERE/tools/miter_corners.py" "$OUT" "$OUT" 2>&1 | grep -v "assert\|Debug" | sed 's/^/    /'
echo "4/4 checks"; python3 "$HERE/tools/check_routing.py" "$OUT" 2>&1 | grep -v "assert\|Debug" | sed 's/^/    /' || true
python3 "$HERE/tools/track_audit.py" "$OUT" 2>&1 | grep -v "assert\|Debug" | sed 's/^/    /'
echo "wrote $OUT"
