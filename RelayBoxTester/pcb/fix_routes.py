#!/usr/bin/env python3
"""Hand-finish the routed board: the last connections Freerouting could not make.

Freerouting left 5 gaps, all around the USB-C socket J3, the VOUT capacitor C16 and U3's GND pins, where a
power track had boxed a GND pad in and the GND pour could not reach it. This script edits the board text
directly (KiCad 10's Python API crashes on removals and saves):

  * J3 VBUS: both VBUS pad pairs drop to B.Cu through vias and join C10 there; CC2 is rerouted to make room
    and IP_LED1's B.Cu run is moved south out of the way.
  * J3 GND pads A1/B12 and A12/B1: short stubs to the shell (SH) pads.
  * C16: the VOUT loop that encircled its GND pad is replaced by a straight C15-C16 track; a GND via is added.
  * U3: the +3V3 loop that boxed in pins 10 and 15 is replaced by a B.Cu jumper; GND vias are added.

The edits match this routing only (every Freerouting run differs). If any track it expects to remove is not
found, it stops and changes nothing.

  python3 fix_routes.py RelayBoxTesterPCB.kicad_pcb
then refill the zones:  kicad-cli pcb drc --refill-zones --save-board ...
"""
import re
import sys
import uuid

OX, OY = 40.0, 40.0  # board origin on the page (build_pcb.py); coordinates below are page mm

# (net, (x1, y1), (x2, y2)) of segments to remove; endpoints matched within 0.02 mm, in either direction
REMOVE_SEG = [
    # IP_LED1 detour west of J3 and its B.Cu run through the VBUS area
    ("/IP_LED1", (45.663, 90.526), (45.663, 86.525)),
    ("/IP_LED1", (45.663, 86.525), (46.593, 85.595)),
    ("/IP_LED1", (46.593, 85.595), (55.374, 85.595)),
    ("/IP_LED1", (55.374, 85.595), (58.21, 82.76)),
    # CC2, rerouted further east
    ("Net-(J3-CC2)", (48.771, 85.75), (49.261, 86.24)),
    ("Net-(J3-CC2)", (49.261, 86.24), (49.261, 89.674)),
    ("Net-(J3-CC2)", (49.261, 89.674), (51.5, 91.91)),
    ("Net-(J3-CC2)", (48.045, 85.75), (48.771, 85.75)),
    # VOUT loop around C16's GND pad (left half)
    ("/VOUT", (69.0, 92.45), (70.5, 90.95)),
    ("/VOUT", (70.5, 90.95), (70.5, 90.177)),
    ("/VOUT", (70.5, 90.177), (71.171, 89.506)),
    ("/VOUT", (71.171, 89.506), (73.266, 89.506)),
    # +3V3 loop round U3's west side
    ("+3V3", (128.254, 120.905), (128.85, 120.905)),
    ("+3V3", (127.353, 121.806), (128.254, 120.905)),
    ("+3V3", (127.353, 127.64), (127.353, 121.806)),
    ("+3V3", (127.741, 128.024), (127.353, 127.64)),
    ("+3V3", (129.912, 128.024), (127.741, 128.024)),
    ("+3V3", (132.55, 125.386), (129.912, 128.024)),
    ("+3V3", (132.55, 124.715), (132.55, 125.386)),
]
REMOVE_VIA = [("/IP_LED1", (46.593, 85.595))]

# new segments: (net, layer, width, [points...]) as a polyline; new vias: (net, x, y, size, drill)
ADD_SEG = [
    # VBUS: A-side pads to via VA, B-side pads to via VB, both to C10 on B.Cu (vias VC1/VC2 at C10)
    ("/VBUS", "F.Cu", 0.5, [(48.045, 81.55), (49.2, 81.55)]),
    ("/VBUS", "F.Cu", 0.6, [(48.045, 86.45), (49.6, 86.45)]),
    ("/VBUS", "B.Cu", 0.6, [(49.6, 86.45), (49.2, 81.55), (55.0, 79.3), (56.35, 77.95)]),
    ("/VBUS", "F.Cu", 0.6, [(55.0, 77.95), (55.0, 79.3)]),
    # CC2: B5 east, then south to R14 pad 1
    ("Net-(J3-CC2)", "F.Cu", 0.25, [(48.045, 85.75), (50.4, 85.75), (50.4, 90.81), (51.5, 91.91)]),
    # IP_LED1: via at the end of the remaining F.Cu run, then B.Cu south of the VBUS area to the existing via
    ("/IP_LED1", "B.Cu", 0.25, [(45.663, 90.526), (54.5, 90.526), (58.21, 86.816), (58.21, 82.76)]),
    # J3 GND pads to the shell pads
    ("GND", "F.Cu", 0.4, [(47.6, 87.25), (47.13, 87.8)]),
    ("GND", "F.Cu", 0.4, [(47.6, 80.75), (47.13, 80.2)]),
    # C16: straight VOUT track from C15 to C16, GND pad to a via
    ("/VOUT", "F.Cu", 0.6, [(69.0, 92.45), (72.0, 92.45)]),
    ("GND", "F.Cu", 0.4, [(72.0, 90.55), (71.0, 89.6)]),
    # U3: pin 9 (+3V3) to a via, B.Cu jumper to the +3V3 track under the chip
    ("+3V3", "F.Cu", 0.4, [(128.85, 120.905), (127.2, 120.905)]),
    ("+3V3", "B.Cu", 0.4, [(127.2, 120.905), (128.205, 119.9), (132.55, 119.9)]),
    # U3: GND pins 10 and 15 to vias
    ("GND", "F.Cu", 0.4, [(128.85, 122.175), (126.0, 122.6)]),
    ("GND", "F.Cu", 0.4, [(138.15, 127.255), (138.0, 128.8)]),
]
ADD_VIA = [
    ("/VBUS", 49.2, 81.55, 0.6, 0.3),
    ("/VBUS", 49.6, 86.45, 0.6, 0.3),
    ("/VBUS", 55.0, 79.3, 0.8, 0.4),
    ("/VBUS", 56.35, 77.95, 0.8, 0.4),
    ("/IP_LED1", 45.663, 90.526, 0.6, 0.3),
    ("GND", 71.0, 89.6, 0.6, 0.3),
    ("+3V3", 127.2, 120.905, 0.6, 0.3),
    ("+3V3", 132.55, 119.9, 0.6, 0.3),
    ("GND", 126.0, 122.6, 0.6, 0.3),
    ("GND", 138.0, 128.8, 0.6, 0.3),
]

TOL = 0.02
BLOCK = re.compile(r"\t\((segment|via)\n.*?\n\t\)\n", re.S)


def close(a, b):
    return abs(a[0] - b[0]) < TOL and abs(a[1] - b[1]) < TOL


def xy(block, key):
    m = re.search(rf"\({key} ([-\d.]+) ([-\d.]+)\)", block)
    return (float(m.group(1)), float(m.group(2))) if m else None


def seg_text(net, layer, w, a, b):
    return (f'\t(segment\n\t\t(start {a[0]:.4f} {a[1]:.4f})\n\t\t(end {b[0]:.4f} {b[1]:.4f})\n'
            f'\t\t(width {w})\n\t\t(layer "{layer}")\n\t\t(net "{net}")\n\t\t(uuid "{uuid.uuid4()}")\n\t)\n')


def via_text(net, x, y, size, drill):
    return (f'\t(via\n\t\t(at {x:.4f} {y:.4f})\n\t\t(size {size})\n\t\t(drill {drill})\n'
            f'\t\t(layers "F.Cu" "B.Cu")\n\t\t(net "{net}")\n\t\t(uuid "{uuid.uuid4()}")\n\t)\n')


def main(path):
    s = open(path).read()
    todo_seg, todo_via = list(REMOVE_SEG), list(REMOVE_VIA)

    def keep(m):
        blk = m.group(0)
        net = re.search(r'\(net "([^"]*)"\)', blk).group(1)
        if m.group(1) == "segment":
            a, b = xy(blk, "start"), xy(blk, "end")
            for t in todo_seg:
                if t[0] == net and ((close(a, t[1]) and close(b, t[2])) or (close(a, t[2]) and close(b, t[1]))):
                    todo_seg.remove(t)
                    return ""
        else:
            p = xy(blk, "at")
            for t in todo_via:
                if t[0] == net and close(p, t[1]):
                    todo_via.remove(t)
                    return ""
        return blk

    s = BLOCK.sub(keep, s)
    if todo_seg or todo_via:
        sys.exit(f"not found, board unchanged (different routing?): {todo_seg + todo_via}")
    add = "".join(seg_text(n, l, w, p[i], p[i + 1]) for n, l, w, p in ADD_SEG for i in range(len(p) - 1))
    add += "".join(via_text(*v) for v in ADD_VIA)
    s = s.rstrip()
    assert s.endswith(")")
    s = s[:-1] + add + ")\n"
    open(path, "w").write(s)
    print(f"removed {len(REMOVE_SEG)} segments and {len(REMOVE_VIA)} via; added "
          f"{sum(len(p) - 1 for *_, p in ADD_SEG)} segments and {len(ADD_VIA)} vias")


if __name__ == "__main__":
    main(sys.argv[1])
