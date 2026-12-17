# Jukebox controller board (KiCad 10). Run from hw/ (or make -C hw).
#   make sch       regenerate the schematic from gen_capture.py (OVERWRITES it)
#   make check     ERC + netlist + netlist-vs-gen_capture check
#   make layout    place + route + silk from scratch (OVERWRITES jukebox.kicad_pcb)
#   make drc       DRC with zone refill + schematic parity, plus the routing checks
#   make fab       Gerbers + drill (zipped), BOM and CPL for JLC into build/fab
#   make cost      fab, then price the BOM from JLC's live parts library
#   make render    top / bottom PNGs into build/
# Once the schematic or board is edited by hand in KiCad, do not run sch/layout again.
KICAD_CLI ?= kicad-cli
B := build

.PHONY: lib sch check layout drc fab cost render clean
$(B):
	@mkdir -p $@
lib:
	python3 gen_lib.py
sch: lib | $(B)
	python3 gen_capture.py
	$(KICAD_CLI) sch upgrade --force jukebox.kicad_sch >/dev/null
check: | $(B)
	$(KICAD_CLI) sch erc --severity-all --units mm --exit-code-violations -o $(B)/erc.rpt jukebox.kicad_sch
	$(KICAD_CLI) sch export netlist --format kicadsexpr -o $(B)/jukebox.net jukebox.kicad_sch
	python3 tools/check_netlist.py $(B)/jukebox.net $(B)/intended_nets.json
layout: check
	python3 build_pcb.py
	./krt_route.sh jukebox.kicad_pcb $(B)/krt_routed.kicad_pcb
	PYTHONPATH=. python3 tools/rotate_board.py $(B)/krt_routed.kicad_pcb $(B)/rotated.kicad_pcb
	python3 finish_pcb.py $(B)/rotated.kicad_pcb jukebox.kicad_pcb
	$(MAKE) drc
drc: | $(B)
	$(KICAD_CLI) pcb drc --refill-zones --schematic-parity --severity-all --units mm -o $(B)/drc.rpt jukebox.kicad_pcb
	@grep -E 'Found|violations|unconnected' $(B)/drc.rpt || true
	@# grade the file as saved too: unfilled planes show up as unrouted pads in pcbnew
	$(KICAD_CLI) pcb drc --severity-error --units mm -o $(B)/drc_as_saved.rpt jukebox.kicad_pcb >/dev/null
	@echo "as saved (no refill): $$(grep -E 'unconnected pads' $(B)/drc_as_saved.rpt)"
	python3 tools/check_routing.py jukebox.kicad_pcb 2>&1 | grep -v 'assert\|Debug'
fab: | $(B)
	@mkdir -p $(B)/fab
	$(KICAD_CLI) pcb export gerbers --layers F.Cu,In1.Cu,In2.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,F.Paste,B.Paste,Edge.Cuts \
		--no-protel-ext -o $(B)/fab/ jukebox.kicad_pcb
	$(KICAD_CLI) pcb export drill --format excellon --excellon-separate-th -o $(B)/fab/ jukebox.kicad_pcb
	$(KICAD_CLI) pcb export pos --format csv --units mm --side both -o $(B)/pos.csv jukebox.kicad_pcb
	python3 tools/jlc_cpl.py $(B)/pos.csv $(B)/fab/jukebox-cpl.csv
	$(KICAD_CLI) sch export bom --fields 'Reference,Value,Footprint,LCSC,$${QUANTITY}' \
		--labels 'Designator,Comment,Footprint,LCSC Part #,Qty' --group-by Value,Footprint,LCSC \
		--ref-range-delimiter '' --exclude-dnp -o $(B)/fab/jukebox-bom.csv jukebox.kicad_sch
	rm -f $(B)/fab/jukebox-gerbers.zip
	cd $(B)/fab && zip -q jukebox-gerbers.zip *.gbr *.drl *.gbrjob
	@echo "upload: $(B)/fab/jukebox-gerbers.zip, BOM $(B)/fab/jukebox-bom.csv, CPL $(B)/fab/jukebox-cpl.csv"
cost: fab
	python3 tools/jlc_cost.py $(B)/fab/jukebox-bom.csv
render: | $(B)
	W=1600 sh tools/render.sh jukebox.kicad_pcb $(B)/top.png F.Cu,F.SilkS,F.Mask,Edge.Cuts
	W=1600 sh tools/render.sh jukebox.kicad_pcb $(B)/bottom.png B.Cu,B.SilkS,B.Mask,Edge.Cuts
clean:
	rm -rf build
