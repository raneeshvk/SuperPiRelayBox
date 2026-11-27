#!/usr/bin/env python3
"""Add the board's zones as plain KiCad text (no pcbnew needed).

KiCad 10's Python API segfaults when saving a board with new zones, so the zones are written here and
filled afterwards by kicad-cli (pcb drc --refill-zones --save-board).

  python3 add_zones.py keepouts RelayBoxTesterPCB.kicad_pcb    before routing: edge keep-out strips
  python3 add_zones.py pour     RelayBoxTesterPCB.kicad_pcb    after routing: GND pour, both layers
"""
import sys
import uuid

OX, OY = 40.0, 40.0          # board origin on the page, as in build_pcb.py
BW, BH = 124.0, 102.0

# GND pour on both layers, over the whole board, with thermal-relief pad connections (easy hand soldering).
POURS = [("GND", layer, [(0.4, 0.4), (BW - 0.4, 0.4), (BW - 0.4, BH - 0.4), (0.4, BH - 0.4)])
         for layer in ("F.Cu", "B.Cu")]

# Keep-out strips along the four edges, on both layers: Freerouting holds tracks only its default clearance
# from the outline, while the board rule wants 0.3 mm, so tracks are not allowed in the outer 0.4 mm.
EDGE = 0.4
STRIPS = [[(0, 0), (BW, 0), (BW, EDGE), (0, EDGE)], [(0, BH - EDGE), (BW, BH - EDGE), (BW, BH), (0, BH)],
          [(0, 0), (EDGE, 0), (EDGE, BH), (0, BH)], [(BW - EDGE, 0), (BW, 0), (BW, BH), (BW - EDGE, BH)]]


def pts_text(pts):
    return " ".join(f"(xy {OX + x:.4f} {OY + y:.4f})" for x, y in pts)


def keepout_text(pts):
    return (f'\t(zone\n\t\t(net 0)\n\t\t(net_name "")\n\t\t(layers "F.Cu" "B.Cu")\n\t\t(uuid "{uuid.uuid4()}")\n'
            f'\t\t(name "edge keep-out")\n\t\t(hatch edge 0.5)\n\t\t(connect_pads\n\t\t\t(clearance 0)\n\t\t)\n'
            f'\t\t(min_thickness 0.25)\n\t\t(filled_areas_thickness no)\n'
            f'\t\t(keepout\n\t\t\t(tracks not_allowed)\n\t\t\t(vias not_allowed)\n\t\t\t(pads allowed)\n'
            f'\t\t\t(copperpour allowed)\n\t\t\t(footprints allowed)\n\t\t)\n'
            f'\t\t(fill\n\t\t\t(thermal_gap 0.5)\n\t\t\t(thermal_bridge_width 0.5)\n\t\t)\n'
            f'\t\t(polygon\n\t\t\t(pts {pts_text(pts)})\n\t\t)\n\t)\n')


def pour_text(net, layer, pts):
    return (f'\t(zone\n\t\t(net "{net}")\n\t\t(layer "{layer}")\n\t\t(uuid "{uuid.uuid4()}")\n'
            f'\t\t(name "GND pour")\n\t\t(hatch edge 0.5)\n\t\t(priority 0)\n'
            f'\t\t(connect_pads\n\t\t\t(clearance 0.25)\n\t\t)\n'
            f'\t\t(min_thickness 0.25)\n\t\t(filled_areas_thickness no)\n'
            f'\t\t(fill yes\n\t\t\t(thermal_gap 0.3)\n\t\t\t(thermal_bridge_width 0.5)\n'
            f'\t\t\t(island_removal_mode 0)\n\t\t)\n'
            f'\t\t(polygon\n\t\t\t(pts {pts_text(pts)})\n\t\t)\n\t)\n')


def main(mode, path):
    s = open(path).read().rstrip()
    assert s.endswith(")"), "unexpected board file ending"
    if mode == "keepouts":
        marker, add = "edge keep-out", "".join(keepout_text(k) for k in STRIPS)
    elif mode == "pour":
        marker, add = "GND pour", "".join(pour_text(*z) for z in POURS)
    else:
        sys.exit(f"unknown mode {mode!r}")
    if f'(name "{marker}")' in s:
        print(f"{marker} already present, nothing added")
        return
    open(path, "w").write(s[:-1] + add + ")\n")
    print(f"added {mode}")


if __name__ == "__main__":
    main(*sys.argv[1:])
