"""Build the RelayBox Tester PCB with KiCad's pcbnew Python API (run inside KiCad's Python).

  build_pcb.py place  <netlist.xml> <board.kicad_pcb> <board.dsn>   place parts, nets, outline, silk
  build_pcb.py dsn    <board.kicad_pcb> <board.dsn>                  export Specctra DSN (zones -> planes)
  build_pcb.py import <board.kicad_pcb> <board.ses>                  import the Freerouting session
  build_pcb.py clean  <board.kicad_pcb>                              one pass of dangling-track removal

Board: 124 x 102 mm, 2 layers, made by JLCPCB. Coordinates below are board mm, origin top-left.
"""
import os
import sys
import xml.etree.ElementTree as ET

import pcbnew

STD = "/app/extensions/Library/footprints"
HERE = os.path.dirname(os.path.abspath(__file__))
MM = pcbnew.FromMM
OX, OY = 40.0, 40.0
BW, BH = 124.0, 102.0
HOLES = ((4.0, 4.0), (121.3, 4.0), (4.0, 70.0), (121.3, BH - 4.0))   # bottom-left one sits above J1


def gk_no_first():
    return 24   # DRC16 pin of R16 NO: the first (square) hole of J1, see generate_pcb_schematic.py


def P(x, y):
    return pcbnew.VECTOR2I(MM(OX + x), MM(OY + y))


def pad_pos(fp, num):
    for p in fp.Pads():
        if p.GetNumber() == num:
            v = p.GetPosition()
            return pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY
    raise KeyError(num)


def put(fps, ref, x, y, rot=0, anchor=None):
    """Place by footprint origin, or (anchor=pad number) so that pad lands on (x, y)."""
    fp = fps[ref]
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(P(x, y))
    if anchor:
        px, py = pad_pos(fp, anchor)
        pos = fp.GetPosition()
        fp.SetPosition(pcbnew.VECTOR2I(pos.x + MM(x - px), pos.y + MM(y - py)))
    return fp


def segment(board, layer, a, b, width=0.15):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(P(*a)); s.SetEnd(P(*b)); s.SetLayer(layer); s.SetWidth(MM(width))
    board.Add(s)


def text(board, s, x, y, size=1.0, rot=0, layer=pcbnew.F_SilkS):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(s); t.SetPosition(P(x, y)); t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size))); t.SetTextThickness(MM(size * 0.15))
    t.SetTextAngleDegrees(rot)
    board.Add(t)


def load_fp(fpid):
    lib, name = fpid.split(":")
    path = os.path.join(HERE, "Tester.pretty") if lib == "Tester" else f"{STD}/{lib}.pretty"
    fp = pcbnew.FootprintLoad(path, name)
    assert fp is not None, fpid
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def cmd_place(net_xml, pcb_path, dsn_path):
    root = ET.parse(net_xml).getroot()
    with open(pcb_path, "w") as f:
        f.write("(kicad_pcb (version 20240108) (generator pcbnew) (general (thickness 1.6)))\n")
    board = pcbnew.LoadBoard(pcb_path)
    tb = board.GetTitleBlock()
    tb.SetTitle("RelayBox Tester PCB"); tb.SetRevision("D"); tb.SetDate("2026-11-27")
    tb.SetCompany("SuperPi Relay Box"); tb.SetComment(0, "2 layers (JLCPCB), through-hole: RP2350-ETH, 2x MCP23017 modules, TP4056 off-board")

    pad_net, netinfo = {}, {}
    for net in root.iter("net"):
        name = net.get("name")
        if name.startswith("unconnected-("):
            name = "unconnected-(" + name[len("unconnected-("):].replace("/", "{slash}")
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
        for nd in net.iter("node"):
            pad_net[(nd.get("ref"), nd.get("pin"))] = name

    fps = {}
    for c in root.iter("comp"):
        ref = c.get("ref")
        fp = load_fp(c.findtext("footprint"))
        fp.SetReference(ref)
        fp.SetValue(c.findtext("value"))
        ts = c.find("tstamps")
        uid = ts.text.strip().split()[-1] if ts is not None else c.findtext("tstamp")
        sp = c.find("sheetpath")
        path = (sp.get("tstamps") if sp is not None else "/") + uid
        fp.SetPath(pcbnew.KIID_PATH(path))
        board.Add(fp)
        for p in fp.Pads():
            nn = pad_net.get((ref, p.GetNumber()))
            if nn:
                p.SetNet(netinfo[nn])
        fps[ref] = fp

    # ---- placement -------------------------------------------------------------------
    # Two copper layers. U1 stands on its end with the GP0-GP9 row (pins 13-24) facing west into the
    # board and the supply row (pins 1-12) facing east into the parts block; the RJ45 overhangs the top
    # edge. (This layout began as a single-sided design, which is why the signals fan out so tidily.)
    #
    # Rev D moved the LiPo off the board (it now hangs under the lid over the modules), which let the
    # modules and J1 come up by 16 mm, and opened FLASH: an empty zone in front of U1's USB-C, so with
    # the lid off a USB-C plug goes straight in. No part of any height goes inside FLASH.
    put(fps, "U1", 114.0, 43.6, 180, anchor="1")    # pin 1 (east, supply); west row at x 96.22
    # buttons: a straight row 12 mm apart, so they look right under the lid. Their driving pins GP7-GP9
    # are on lanes 2.54 mm apart, so each track takes one short jog in the empty top band.
    put(fps, "SW2", 60.0, 18.20, 180)        # UP    <- GP7 (pin 15)
    put(fps, "SW3", 72.0, 18.20, 180)        # NEXT  <- GP8 (pin 14)
    put(fps, "SW4", 84.0, 18.20, 180)        # START <- GP9 (pin 13)
    # LCD header, vertical, right beside U1's west row: pins 1-5 are level with U1 pins 20-24, so DIN, CLK,
    # GND, CS and DC are straight 4 mm tracks. RST, BL, VCC (pins 6-8) come up from below.
    put(fps, "J2", 92.0, 33.44, 0, anchor="1")
    put(fps, "BZ1", 34.0, 26.0, 0)                  # buzzer, under the lid's sound holes
    put(fps, "J3", 121.5, 78.5, 0)                  # wires from the TP4056 OUT+/OUT-, below SW1
    # right-hand parts block, fed by U1's supply row. The FLASH zone in front of U1's USB-C (x 98.5..112,
    # y 46.5..69.5) holds NO parts at all, so a USB-C plug has open space in front of the socket. The
    # small parts stand in a column east of it and the rest sit in a row below it.
    put(fps, "R7", 113.6, 48.0, 0)           # 4k7 to the LM4040
    put(fps, "R1", 113.6, 51.5, 0)           # battery divider, high side
    put(fps, "R2", 113.6, 55.0, 0)           # battery divider, low side
    put(fps, "R3", 113.6, 58.5, 0)           # buzzer base resistor
    put(fps, "R4", 113.6, 62.0, 0)
    put(fps, "C1", 114.0, 65.8, 0)
    # below FLASH, and east of x 100: west of that is the fan-out from U3's PA column to the R24-R17 group
    put(fps, "U4", 101.5, 72.5, 0)           # LM4040-2.0
    put(fps, "Q1", 109.0, 72.5, 0)
    put(fps, "C2", 119.3, 71.5, 0)           # 47 uF on VSYS
    put(fps, "D1", 101.5, 77.0, 0)           # 1N5817: VBAT_SW -> VSYS
    put(fps, "D2", 109.0, 81.0, 0)           # 1N4148
    put(fps, "SW1", 121.0, 56.0, 90)         # POWER; rot 90 points the lever east, out of the right wall
    # I2C pull-ups, in the gap between the two modules
    put(fps, "R5", 48.0, 50.0, 0)
    put(fps, "R6", 54.0, 50.0, 0)
    # inputs: MCP23017 modules upside down, rotated so the PB header faces the left J1 group and the PA
    # header the right one (U2: R9-R16 | R1-R8, U3: R25-R32 | R17-R24); J1 groups are 25.4 mm apart
    AX = (14.39, 39.79, 65.19, 90.59)
    put(fps, "U2", (AX[0] + AX[1]) / 2, 55.0, 90)
    put(fps, "U3", (AX[2] + AX[3]) / 2, 55.0, 90)
    # J1 wire holes along the bottom edge (cable exits the bottom wall); group g is centred under AX[g]
    put(fps, "J1", AX[0] - 8.89, 88.0, 0, anchor=str(gk_no_first()))
    for i, (hx, hy) in enumerate(HOLES):
        put(fps, f"H{i + 1}", hx, hy)
        fps[f"H{i + 1}"].Reference().SetVisible(False)

    # small parts: reference designators off the silkscreen (they stay in the BOM / position files)
    for ref, fp in fps.items():
        if ref.startswith(("R", "C", "D", "Q", "U4")) and ref[1:].isdigit():
            fp.Reference().SetVisible(False)
    # these are named by the silkscreen texts below ("U2 0x27", "U3 0x26", "POWER", "TP4056 OUT")
    for ref in ("U1", "U2", "U3", "SW1", "BZ1", "J2"):
        fps[ref].Reference().SetVisible(False)

    # ---- outline and silkscreen -----------------------------------------------------------
    for a, b in (((0, 0), (BW, 0)), ((BW, 0), (BW, BH)), ((BW, BH), (0, BH)), ((0, BH), (0, 0))):
        segment(board, pcbnew.Edge_Cuts, a, b, 0.1)
    for s_, x, y in (("UP", 56.75, 24.5), ("NEXT", 68.75, 24.5), ("START", 80.75, 24.5),
                     ("POWER", 120.0, 45.0), ("LCD", 92.0, 30.5), ("BUZZER", 34.0, 17.5),
                     ("U2 0x27", 20.0, 33.0), ("U3 0x26", 84.0, 33.0),
                     ("RelayBox Tester Rev D", 55.0, 42.0),
                     ("TP4056 USB-C module", 15.3, 15.5), ("foam tape, USB-C to the left", 15.3, 18.5),
                     ("LiPo 3.7 V: taped under the lid", 55.0, 74.0),
                     ("DRC16-70S cable (hole labels = DRC16 pin numbers)", 55.0, 77.5)):
        text(board, s_, x, y, 1.0)
    text(board, "FLASH", 105.25, 56.5, 1.2)
    text(board, "keep clear", 105.25, 59.0, 1.0)
    for i, s_ in enumerate(("DIN", "CLK", "GND", "CS", "DC", "RST", "BL", "VCC")):   # J2 pin labels
        text(board, s_, 94.2, 33.44 + 2.54 * i, 0.8, 90)
    # bay outline for the taped-on charger module, and the keep-low corridor in front of U1's USB-C
    for x0, y0, x1, y1 in ((2.0, 8.5, 28.6, 25.8), (98.5, 46.5, 112.0, 69.5)):
        for a_, b_ in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            segment(board, pcbnew.F_SilkS, a_, b_, 0.15)

    pcbnew.SaveBoard(pcb_path, board)
    print("placed", len(fps), "footprints;", len(netinfo), "nets")


def cmd_dsn(pcb_path, dsn_path):
    """Export the Specctra DSN (after add_zones.py keepouts, so the edge strips go out as keep-outs)."""
    board = pcbnew.LoadBoard(pcb_path)
    print("DSN:", pcbnew.ExportSpecctraDSN(board, dsn_path))


# KiCad 10's Python API only copes with one LoadBoard() per process (a second call returns a raw SWIG
# object), and removing items invalidates later calls. So each finishing step is its own command and
# run_pcb.sh calls them in sequence.

def cmd_import(pcb_path, ses_path):
    board = pcbnew.LoadBoard(pcb_path)
    print("SES import:", pcbnew.ImportSpecctraSES(board, ses_path))
    pcbnew.SaveBoard(pcb_path, board)


def cmd_clean(pcb_path):
    """One pass: delete track segments with a dangling end (autorouter leftovers). Prints the count."""
    board = pcbnew.LoadBoard(pcb_path)
    board.BuildConnectivity()
    conn = board.GetConnectivity()
    # GND is routed as ordinary tracks (the pour is added after routing), so every net is checked
    zone_nets = set()
    dead = [t for t in board.GetTracks() if t.GetClass() == "PCB_TRACK" and t.GetNetname() not in zone_nets
            and conn.TestTrackEndpointDangling(t, False)]
    for t in dead:
        board.Remove(t)
    if dead:
        pcbnew.SaveBoard(pcb_path, board)
    print(len(dead))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "place":
        cmd_place(*sys.argv[2:5])
    elif cmd == "dsn":
        cmd_dsn(*sys.argv[2:4])
    elif cmd == "import":
        cmd_import(*sys.argv[2:4])
    elif cmd == "clean":
        cmd_clean(sys.argv[2])
