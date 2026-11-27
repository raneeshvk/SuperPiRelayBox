#!/bin/sh
# Rebuild the tester PCB: schematic -> netlist -> placement -> Freerouting -> GND pours -> DRC.
# Usage: ./run_pcb.sh /path/to/freerouting-2.1.0.jar
# WARNING: re-routes from scratch and overwrites RelayBoxTesterPCB.kicad_pcb.
set -e
cd "$(dirname "$0")"
FR="${1:?path to freerouting jar}"
K="flatpak run --command=kicad-cli org.kicad.KiCad"
PY="flatpak run --command=python3 org.kicad.KiCad"
mkdir -p _build
python3 generate_pcb_schematic.py
$K sch erc --severity-all -o _build/erc.rpt RelayBoxTesterPCB.kicad_sch >/dev/null
grep "ERC messages" _build/erc.rpt
$K sch export netlist --format kicadxml -o _build/net.xml RelayBoxTesterPCB.kicad_sch >/dev/null
$PY build_pcb.py place _build/net.xml RelayBoxTesterPCB.kicad_pcb _build/board.dsn 2>/dev/null | grep placed
python3 add_zones.py RelayBoxTesterPCB.kicad_pcb      # zones as text; kicad-cli fills them at the end
$PY build_pcb.py dsn RelayBoxTesterPCB.kicad_pcb _build/board.dsn 2>/dev/null | grep DSN
# +10 um clearance margin for the autorouter so unit rounding never breaks KiCad's rules
sed -i -e 's/(clearance 200)/(clearance 210)/g' -e 's/(clearance 250)/(clearance 260)/g' \
       -e 's/(clearance 300)/(clearance 310)/g' _build/board.dsn
# Freerouting results vary from run to run: route up to 3 times and keep the session with the fewest
# unrouted connections (stop early on a complete route).
best=999
for attempt in 1 2 3; do
    java -Djava.awt.headless=true -jar "$FR" -de _build/board.dsn -do _build/try.ses -mp 80 --gui.enabled=false \
        > _build/freerouting_$attempt.log 2>&1 || true
    left=$(grep -o '"incomplete_count": [0-9]*' _build/freerouting_$attempt.log | tail -1 | grep -o '[0-9]*$')
    echo "routing attempt $attempt: ${left:-?} unrouted"
    if [ -n "$left" ] && [ "$left" -lt "$best" ]; then best=$left; cp _build/try.ses _build/board.ses; fi
    if [ "$best" = "0" ]; then break; fi
done
$PY build_pcb.py import RelayBoxTesterPCB.kicad_pcb _build/board.ses 2>/dev/null | grep "SES" || true
[ "$(grep -c '(segment' RelayBoxTesterPCB.kicad_pcb)" -gt 100 ] || { echo "route import failed"; exit 1; }
removed=0
for pass in 1 2 3 4 5 6 7 8; do
    # a teardown segfault after saving is harmless: treat "no count printed" as "try another pass"
    n=$($PY build_pcb.py clean RelayBoxTesterPCB.kicad_pcb 2>/dev/null | grep -E "^[0-9]+$" | tail -1) || true
    if [ -z "$n" ]; then n=1; fi
    removed=$((removed + n))
    if [ "$n" = "0" ]; then break; fi
done
echo "removed dangling segments: $removed"
$K pcb drc --severity-all --schematic-parity --refill-zones --save-board -o _build/drc.rpt RelayBoxTesterPCB.kicad_pcb | tail -4
# Freerouting usually leaves a few connections around the USB-C socket. fix_routes.py finishes the routing
# committed in this repo; after a fresh autoroute, finish the remaining ones by hand in KiCad (see README.md).
