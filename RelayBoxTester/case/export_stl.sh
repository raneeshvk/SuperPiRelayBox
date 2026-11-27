#!/bin/sh
# Export the printable parts and preview images (OpenSCAD 2021.01 or newer).
#   ./export_stl.sh            ribbon-cable version
#   ./export_stl.sh round      round (sleeved bundle) cable exit
set -e
cd "$(dirname "$0")"
CABLE="${1:-ribbon}"
mkdir -p stl images
for p in base lid button retainer; do
    openscad -q -o "stl/$p.stl" -D "part=\"$p\"" -D "cable=\"$CABLE\"" relaybox_tester_case.scad
    echo "stl/$p.stl"
done
openscad -q -o images/assembly.png --imgsize=1600,1200 --viewall --autocenter --colorscheme=Tomorrow \
    --camera=0,0,0,55,0,25,0 -D 'part="assembly"' -D "cable=\"$CABLE\"" relaybox_tester_case.scad
openscad -q -o images/base.png --imgsize=1600,1200 --viewall --autocenter --colorscheme=Tomorrow \
    --camera=0,0,0,50,0,205,0 -D 'part="base"' -D "cable=\"$CABLE\"" relaybox_tester_case.scad
openscad -q -o images/lid_underside.png --imgsize=1600,1200 --viewall --autocenter --colorscheme=Tomorrow \
    --camera=0,0,0,40,0,20,0 -D 'part="lid"' -D "cable=\"$CABLE\"" relaybox_tester_case.scad
echo "images/*.png"
