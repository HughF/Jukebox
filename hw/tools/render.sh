#!/bin/sh
# render.sh <board> <out.png> [layers] — quick-look PNG of the board via kicad-cli + rsvg-convert
B=$1; O=$2; L=${3:-F.Cu,F.Fab,F.CrtYd,Edge.Cuts,F.SilkS}
T=$(mktemp -d)
kicad-cli pcb export svg --mode-single --fit-page-to-board --exclude-drawing-sheet -l "$L" -o "$T/b.svg" "$B" >/dev/null 2>&1
rsvg-convert -w ${W:-1800} -b white "$T/b.svg" -o "$O"
rm -rf "$T"
