#!/usr/bin/env python3
"""Append the copper zones to the routed board as plain KiCad text (no pcbnew needed).

KiCad 10's Python API segfaults when saving a board with new zones, so the zones are written here and
filled afterwards by kicad-cli (pcb drc --refill-zones --save-board).

  python3 add_zones.py RelayBoxTesterPCB.kicad_pcb
"""
import sys
import uuid

OX, OY = 40.0, 40.0          # board origin on the page, as in build_pcb.py
BW, BH = 140.0, 118.0

# (net, layer, priority, polygon in board mm, pad connection, clearance)
ZONES = [
    # VBUS/VBAT are routed as 0.6 mm tracks on 2 oz copper (see README). Power zones were tried and dropped:
    # they cut the GND pour away from the decoupling-capacitor and USB-C GND pads inside them.
    # GND on both layers, whole board
    ("GND", "F.Cu", 0, [(0.5, 0.5), (BW - 0.5, 0.5), (BW - 0.5, BH - 0.5), (0.5, BH - 0.5)], "thermal", 0.3),
    ("GND", "B.Cu", 0, [(0.5, 0.5), (BW - 0.5, 0.5), (BW - 0.5, BH - 0.5), (0.5, BH - 0.5)], "thermal", 0.3),
]


def zone_text(net, layer, priority, pts, connect, clearance):
    xy = " ".join(f"(xy {OX + x:.4f} {OY + y:.4f})" for x, y in pts)
    return (f'\t(zone\n\t\t(net "{net}")\n\t\t(layer "{layer}")\n\t\t(uuid "{uuid.uuid4()}")\n'
            f'\t\t(hatch edge 0.5)\n\t\t(priority {priority})\n'
            f'\t\t(connect_pads{" yes" if connect == "yes" else ""}\n\t\t\t(clearance {clearance})\n\t\t)\n'
            f'\t\t(min_thickness 0.25)\n\t\t(filled_areas_thickness no)\n'
            f'\t\t(fill yes\n\t\t\t(thermal_gap 0.35)\n\t\t\t(thermal_bridge_width 0.5)\n'
            f'\t\t\t(island_removal_mode 0)\n\t\t)\n'
            f'\t\t(polygon\n\t\t\t(pts {xy})\n\t\t)\n\t)\n')


def main(path):
    s = open(path).read().rstrip()
    assert s.endswith(")"), "unexpected board file ending"
    if "\t(zone\n" in s:
        print("zones already present, nothing added")
        return
    s = s[:-1] + "".join(zone_text(*z) for z in ZONES) + ")\n"
    open(path, "w").write(s)
    print(f"added {len(ZONES)} zones")


if __name__ == "__main__":
    main(sys.argv[1])
