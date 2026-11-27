#!/bin/sh
# Fabrication outputs for JLCPCB (2-layer, 1.6 mm FR-4, HASL, any colour), from RelayBoxTesterPCB.kicad_pcb:
#   jlcpcb/RelayBoxTesterPCB_gerbers.zip   upload this on jlcpcb.com for the bare PCB
#   jlcpcb/bom.csv                         parts list: every part is through-hole and hand-soldered
set -e
cd "$(dirname "$0")"
K="flatpak run --command=kicad-cli org.kicad.KiCad"
B=RelayBoxTesterPCB.kicad_pcb
rm -rf jlcpcb && mkdir -p jlcpcb/gerbers
$K pcb export gerbers -o jlcpcb/gerbers/ --subtract-soldermask --check-zones \
    -l F.Cu,B.Cu,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts $B >/dev/null
$K pcb export drill -o jlcpcb/gerbers/ --format excellon --excellon-units mm --excellon-separate-th \
    --generate-map --map-format gerberx2 $B >/dev/null
$K sch export bom -o jlcpcb/bom.csv --fields 'Reference,Value,Footprint,${QUANTITY}' \
    --group-by Value,Footprint --ref-range-delimiter "" RelayBoxTesterPCB.kicad_sch >/dev/null
(cd jlcpcb/gerbers && rm -f ../RelayBoxTesterPCB_gerbers.zip && zip -q ../RelayBoxTesterPCB_gerbers.zip *)
ls jlcpcb jlcpcb/gerbers
