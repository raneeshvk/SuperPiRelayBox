"""Build the RelayBox Tester PCB with KiCad's pcbnew Python API (run inside KiCad's Python).

  build_pcb.py place  <netlist.xml> <board.kicad_pcb> <board.dsn>   place parts, nets, outline, silk
  build_pcb.py dsn    <board.kicad_pcb> <board.dsn>                  export Specctra DSN (zones -> planes)
  build_pcb.py import <board.kicad_pcb> <board.ses>                  import the Freerouting session
  build_pcb.py clean  <board.kicad_pcb>                              one pass of dangling-track removal

Board: 140 x 118 mm, 2 layers. Coordinates below are board mm, origin top-left.
"""
import os
import sys
import xml.etree.ElementTree as ET

import pcbnew

STD = "/app/extensions/Library/footprints"
HERE = os.path.dirname(os.path.abspath(__file__))
MM = pcbnew.FromMM
OX, OY = 40.0, 40.0
BW, BH = 140.0, 118.0
HOLES = ((4.0, 4.0), (BW - 4.0, 4.0), (4.0, BH - 4.0), (BW - 4.0, BH - 4.0))


def gk_no_first():
    return 14   # DRC16 pin of R9 NO: the first (square) hole of J1, see generate_pcb_schematic.py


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
    tb.SetTitle("RelayBox Tester PCB"); tb.SetRevision("A"); tb.SetDate("2026-11-26")
    tb.SetCompany("SuperPi Relay Box"); tb.SetComment(0, "RP2350-ETH plug-in, MCP23017 x2, IP5306 charger")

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
    put(fps, "BT1", 46.0, 20.0)                                  # 18650 holder, top-left
    put(fps, "U1", 141.0 - 44.94, 29.64, 90, anchor="1")         # RP2350-ETH: RJ45 overhangs the right edge by 1 mm
    # left edge: USB-C (charge) and power switch facing out
    put(fps, "J3", 4.0, 44.0, 270)
    put(fps, "SW1", 3.6, 58.0, 270)
    # IP5306 cluster
    put(fps, "U4", 22.0, 44.0, 0)
    # IP5306 thermal vias: the library's 0.2 mm drills are below JLCPCB's standard 0.3 mm minimum
    for pad in fps["U4"].Pads():
        if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and pad.GetDrillSize().x < pcbnew.FromMM(0.3):
            pad.SetDrillSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.3), pcbnew.FromMM(0.3)))
            pad.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(0.6), pcbnew.FromMM(0.6)))
    put(fps, "L1", 32.0, 44.0, 90)
    for ref, x, y in (("R13", 11.5, 37.0), ("R14", 11.5, 51.0),
                      ("C10", 15.0, 37.0), ("R10", 18.0, 37.0), ("C11", 21.0, 37.0),
                      ("C12", 26.0, 37.0), ("R12", 29.0, 37.0), ("C13", 32.0, 37.0),
                      ("C14", 26.0, 51.5), ("C15", 29.0, 51.5), ("C16", 32.0, 51.5),
                      ("R11", 15.0, 51.5), ("R1", 38.0, 37.0), ("R2", 41.0, 37.0), ("C1", 44.0, 37.0)):
        put(fps, ref, x, y, 90)
    put(fps, "D3", 9.0, 64.5, 0)
    put(fps, "D4", 14.0, 64.5, 0)
    put(fps, "SW5", 19.0, 60.0, 0)                               # PWR KEY (tall, through the lid)
    put(fps, "D1", 38.0, 51.5, 90)
    # buzzer + driver, I2C pull-ups
    put(fps, "BZ1", 52.0, 40.0, 0)
    for ref, x, y, r in (("Q1", 67.0, 36.0, 0), ("D2", 67.0, 41.0, 0), ("R3", 71.0, 36.0, 90), ("R4", 74.0, 36.0, 90),
                         ("R5", 80.0, 36.0, 90), ("R6", 83.0, 36.0, 90)):
        put(fps, ref, x, y, r)
    # UI: three tall buttons under the lid, LCD header
    put(fps, "SW2", 100.0, 40.0, 0)
    put(fps, "SW3", 113.0, 40.0, 0)
    put(fps, "SW4", 126.0, 40.0, 0)
    put(fps, "J2", 100.0, 54.0, 90, anchor="1")
    # inputs: MCP23017s upright (GPB0-7 = pins 1-8 on the left, GPA0-7 = pins 21-28 on the right),
    # each 4x1k array beside the pins it feeds, a 15 mm wiring channel above J1
    # array columns 25.4 mm apart, matching the J1 hole groups below them
    AX = (30.0, 55.4, 80.8, 106.2)
    put(fps, "U2", (AX[0] + AX[1]) / 2, 79.0, 0)
    put(fps, "U3", (AX[2] + AX[3]) / 2, 79.0, 0)
    put(fps, "RN3", AX[0], 74.0, 90); put(fps, "RN4", AX[0], 81.0, 90)    # R9-R16  -> U2 GPB
    put(fps, "RN1", AX[1], 74.0, 90); put(fps, "RN2", AX[1], 81.0, 90)    # R1-R8   -> U2 GPA
    put(fps, "RN7", AX[2], 74.0, 90); put(fps, "RN8", AX[2], 81.0, 90)    # R25-R32 -> U3 GPB
    put(fps, "RN5", AX[3], 74.0, 90); put(fps, "RN6", AX[3], 81.0, 90)    # R17-R24 -> U3 GPA
    put(fps, "C2", (AX[0] + AX[1]) / 2, 68.0, 0)
    put(fps, "C3", (AX[2] + AX[3]) / 2, 68.0, 0)
    put(fps, "R7", (AX[0] + AX[1]) / 2 + 6.5, 91.0, 0)
    put(fps, "R8", (AX[2] + AX[3]) / 2 + 6.5, 91.0, 0)
    # J1 wire holes along the bottom edge (cable exits the bottom wall); group g is centred under AX[g]
    put(fps, "J1", AX[0] - 8.89, 104.0, 0, anchor=str(gk_no_first()))
    for i, (hx, hy) in enumerate(HOLES):
        put(fps, f"H{i + 1}", hx, hy)
        fps[f"H{i + 1}"].Reference().SetVisible(False)

    # small parts: reference designators off the silkscreen (they stay in the BOM / position files)
    for ref, fp in fps.items():
        if ref[:2] in ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "C1", "C2", "C3", "RN", "D1", "D2", "D3", "D4", "Q1") \
                or ref.startswith(("R", "C")) and ref[1:].isdigit():
            fp.Reference().SetVisible(False)
    # these are named by the silkscreen texts below ("U2 0x27", "U3 0x26", "POWER")
    for ref in ("U2", "U3", "SW1"):
        fps[ref].Reference().SetVisible(False)

    # ---- outline and silkscreen -----------------------------------------------------------
    for a, b in (((0, 0), (BW, 0)), ((BW, 0), (BW, BH)), ((BW, BH), (0, BH)), ((0, BH), (0, 0))):
        segment(board, pcbnew.Edge_Cuts, a, b, 0.1)
    for s_, x, y in (("UP", 103.25, 49.0), ("NEXT", 116.25, 49.0), ("START", 129.25, 49.0),
                     ("USB-C CHARGE", 12.0, 33.5), ("POWER", 9.0, 58.0), ("CHG", 9.0, 67.0), ("BAT", 14.0, 67.0),
                     ("PWR KEY", 22.25, 68.0), ("LCD", 108.9, 57.0), ("U2 0x27", 42.0, 66.0), ("U3 0x26", 96.0, 66.0),
                     ("RelayBox Tester Rev A", 70.0, 63.0)):
        text(board, s_, x, y, 1.0)
    text(board, "DRC16-70S cable (hole labels = DRC16 pin numbers)", 70.0, 116.3, 1.0)

    pcbnew.SaveBoard(pcb_path, board)
    print("placed", len(fps), "footprints;", len(netinfo), "nets")


def cmd_dsn(pcb_path, dsn_path):
    """Export the Specctra DSN after add_zones.py: the GND zones go out as planes, so the autorouter
    connects GND pads to the plane with vias instead of routing GND tracks."""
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
    # zones are not filled yet at this point, so tracks ending on a plane would look dangling: skip zone nets
    zone_nets = {"GND"}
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
