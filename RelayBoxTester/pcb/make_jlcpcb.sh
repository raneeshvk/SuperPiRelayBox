#!/bin/sh
# Fabrication outputs for JLCPCB, from RelayBoxTesterPCB.kicad_pcb:
#   jlcpcb/RelayBoxTesterPCB_gerbers.zip   upload this for the bare PCB
#   jlcpcb/bom_jlcpcb.csv, cpl_jlcpcb.csv  only for JLCPCB SMT assembly (optional; the board is hand-solderable)
set -e
cd "$(dirname "$0")"
K="flatpak run --command=kicad-cli org.kicad.KiCad"
B=RelayBoxTesterPCB.kicad_pcb
rm -rf jlcpcb && mkdir -p jlcpcb/gerbers
$K pcb export gerbers -o jlcpcb/gerbers/ --subtract-soldermask --check-zones \
    -l F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts $B >/dev/null
$K pcb export drill -o jlcpcb/gerbers/ --format excellon --excellon-units mm --excellon-separate-th \
    --generate-map --map-format gerberx2 $B >/dev/null
$K pcb export pos -o jlcpcb/pos.csv --format csv --units mm --side both $B >/dev/null
$K sch export bom -o jlcpcb/bom_raw.csv --fields 'Reference,Value,Footprint,${QUANTITY},LCSC' \
    --group-by Value,Footprint --ref-range-delimiter "" RelayBoxTesterPCB.kicad_sch >/dev/null
(cd jlcpcb/gerbers && rm -f ../RelayBoxTesterPCB_gerbers.zip && zip -q ../RelayBoxTesterPCB_gerbers.zip *)

python3 - <<'EOF'
import csv
# hand-soldered through-hole parts (U4, J3 and SW1 have plated holes too, but are SMD parts)
THT = ("BatteryHolder", "Buzzer", "DRC16", "PinHeader", "SW_PUSH", "RP2350", "MountingHole")
# CPL: JLCPCB column names; SMD parts only (through-hole parts are soldered by hand)
with open("jlcpcb/pos.csv") as f, open("jlcpcb/cpl_jlcpcb.csv", "w", newline="") as o:
    w = csv.writer(o)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for r in csv.DictReader(f):
        if r["Package"].startswith(THT):
            continue
        w.writerow([r["Ref"], f'{float(r["PosX"]):.3f}mm', f'{float(r["PosY"]):.3f}mm',
                    "Top" if r["Side"] == "top" else "Bottom", f'{float(r["Rot"]) % 360:.0f}'])
smd = {r["Ref"] for r in csv.DictReader(open("jlcpcb/pos.csv")) if not r["Package"].startswith(THT)}
# BOM: JLCPCB column names; only the SMD parts in the CPL, so assembly is quoted for those alone
with open("jlcpcb/bom_raw.csv") as f, open("jlcpcb/bom_jlcpcb.csv", "w", newline="") as o:
    w = csv.writer(o)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for r in csv.DictReader(f):
        refs = [x for x in r["Reference"].replace(",", " ").split() if x in smd]
        if refs:
            w.writerow([r["Value"], ",".join(refs), r["Footprint"].split(":")[-1], r.get("LCSC", "")])
EOF
rm -f jlcpcb/pos.csv jlcpcb/bom_raw.csv
ls jlcpcb
