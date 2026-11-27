#!/usr/bin/env python3
"""Generate the RelayBox Tester PCB schematic (KiCad project in this folder).

Through-hole parts only (no SMD). Plug-in modules:
  - Waveshare RP2350-ETH on 2x 1x12 sockets, RJ45 at the board edge
  - 2x Waveshare MCP23017 IO Expansion Boards, upside down on 2x 1x10 + 1x6 sockets: 32 inputs, 0x27 / 0x26
  - TP4056 USB-C charger module (off-board, wired to J3) holding a 1-cell 3.7 V LiPo
On the board: power slide switch, 1N5817 into VSYS, battery divider, active buzzer + 2N3904 driver,
3 tall tactile buttons, 1x8 header for the Waveshare 1.9" LCD, I2C pull-ups, and
J1: 2x35 plated holes, one per DRC16 pin: wires are soldered straight to the DRC16-70S cups.
The relay NO lines go straight to the MCP23017 inputs (internal pull-ups on).
The netlist matches the module-based design in ../hardware and the firmware's pins.h.

Run:  python3 generate_pcb_schematic.py
"""
import json
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "RelayBox", "hardware"))
import generate_kicad as gk  # noqa: E402
from generate_kicad import Sym, Sheet, SYMS, q, n, eff, G  # noqa: E402

gk.PROJECT = PROJECT = "RelayBoxTesterPCB"
gk.REV = "A"
gk._NS = uuid.UUID("9c1d7a44-2e6b-4f0e-b3a5-5e57b0a2d0c1")
gk._cnt[0] = 0
OUT = HERE


def poly(pts, w=0.254, fill="none"):
    p = " ".join(f"(xy {n(x)} {n(y)})" for x, y in pts)
    return f"(polyline (pts {p}) (stroke (width {n(w)}) (type default)) (fill (type {fill})))"


def rect_g(x0, y0, x1, y1, w=0.254, fill="none"):
    return (f"(rectangle (start {n(x0)} {n(y0)}) (end {n(x1)} {n(y1)}) "
            f"(stroke (width {n(w)}) (type default)) (fill (type {fill})))")


def ic(name, ref, desc, left, right, fp, top=(), bottom=(), width=12.7):
    """Box symbol. left/right: lists of (num, name, type) top->bottom (None = gap).
    top/bottom: (num, name, type, x)."""
    rows = max(len(left), len(right))
    h = (rows + 1) * G
    y0 = (rows - 1) * G / 2
    s = Sym(name, ref, name, desc, ref_at=(-width / 2, h / 2 + 3.81), val_at=(-width / 2, -h / 2 - 3.81))
    s.rect(-width / 2, h / 2, width / 2, -h / 2)
    for i, p in enumerate(left):
        if p:
            s.pin(p[0], p[1], p[2], -width / 2 - G, y0 - G * i, 0, hide=len(p) > 3 and p[3])
    for i, p in enumerate(right):
        if p:
            s.pin(p[0], p[1], p[2], width / 2 + G, y0 - G * i, 180, hide=len(p) > 3 and p[3])
    for p in top:
        s.pin(p[0], p[1], p[2], p[3], h / 2 + G, 270, hide=len(p) > 4 and p[4])
    for p in bottom:
        s.pin(p[0], p[1], p[2], p[3], -h / 2 - G, 90, hide=len(p) > 4 and p[4])
    s.footprint = fp
    return s


def two_pin(key, name, ref, desc, gfx, fp, names=("~", "~"), types=("passive", "passive")):
    s = Sym(name, ref, name, desc, hide_pin_names=names == ("~", "~"), ref_at=(3.81, 1.27), val_at=(3.81, -1.27))
    s.gfx.extend(gfx)
    s.pin("1", names[0], types[0], 0, 5.08, 270)
    s.pin("2", names[1], types[1], 0, -5.08, 90)
    s.footprint = fp
    SYMS[key] = s
    return s


# =============================================================================
# Symbols
# =============================================================================
# RP2350-ETH: same pin numbering as ../hardware (left 1-12 top->bottom, right 13-24 bottom->top)
s = Sym("RP2350-ETH", "U", "RP2350-ETH", "Waveshare RP2350-ETH module (plugs into 2x 1x12 sockets).",
        ref_at=(-15.24, 19.05), val_at=(2.54, -19.05))
s.rect(-15.24, 16.51, 15.24, -16.51)
left = [("VBUS", "passive"), ("VSYS", "passive"), ("GND", "power_in"), ("3V3_EN", "input"),
        ("3V3(OUT)", "power_out"), ("ADC_VREF", "passive"), ("GP28/ADC2", "bidirectional"), ("AGND", "passive"),
        ("GP27/ADC1", "bidirectional"), ("GP26/ADC0", "bidirectional"), ("RUN", "input"), ("GP22", "bidirectional")]
right = [("GP0", "bidirectional"), ("GP1", "bidirectional"), ("GND", "passive"), ("GP2", "bidirectional"),
         ("GP3", "bidirectional"), ("GP4", "bidirectional"), ("GP5", "bidirectional"), ("GND", "passive"),
         ("GP6", "bidirectional"), ("GP7", "bidirectional"), ("GP8", "bidirectional"), ("GP9", "bidirectional")]
for i, (nm, typ) in enumerate(left):
    s.pin(i + 1, nm, typ, -17.78, 13.97 - G * i, 0)
for i, (nm, typ) in enumerate(right):
    s.pin(24 - i, nm, typ, 17.78, 13.97 - G * i, 180)
s.footprint = "Tester:RP2350-ETH_Socket"
SYMS["RP"] = s

# Waveshare MCP23017 IO Expansion Board (38 x 23 mm), plugged in upside down.
# Pin numbers are the carrier footprint's: 1-10 = PB header (VCC, GND, PB7..PB0), 11-20 = PA header
# (VCC, GND, PA0..PA7), 21-26 = the 6-pad I2C column (VCC, GND, SDA, SCL, INTA, INTB; pin 21 = square pad).
# The module has its own decoupling and reset pull-up; A0-A2 are solder jumpers on the module (open = 1).
SYMS["MCPMOD"] = ic(
    "MCP23017_Module", "U", "Waveshare MCP23017 IO Expansion Board, 16 I/O, I2C (plugs into 2x 1x10 + 1x6 sockets).",
    left=[(21, "VCC", "power_in"), (1, "VCC", "power_in"), (11, "VCC", "power_in"), None,
          (23, "SDA", "bidirectional"), (24, "SCL", "input"), (25, "INTA", "output"), (26, "INTB", "output"),
          None, None, None, None, None, None, (22, "GND", "power_in"), (2, "GND", "power_in"), (12, "GND", "power_in")],
    right=[(13 + i, f"GPA{i}", "bidirectional") for i in range(8)] + [None] +
          [(10 - i, f"GPB{i}", "bidirectional") for i in range(8)],
    fp="Tester:Waveshare_MCP23017_Module_Inverted", width=15.24)

# J1: 2x35 plated holes for wires to the DRC16-70S (pin n = DRC16 pin n)
s = Sym("DRC16_Wire_Pads", "J", "DRC16_Wire_Pads",
        "70 plated holes (2x35, 2.54 mm): solder a wire from hole n to DRC16-70S pin n.",
        hide_pin_names=True, ref_at=(-5.08, 48.26), val_at=(-5.08, -48.26))
s.rect(-5.08, 45.72, 5.08, -45.72)
for i in range(35):
    s.pin(i + 1, "~", "passive", -7.62, 43.18 - G * i, 0)
    s.pin(i + 36, "~", "passive", 7.62, 43.18 - G * i, 180)
s.footprint = "Tester:DRC16_WirePads_2x35"
SYMS["J70"] = s

s = Sym("Conn_LCD_1x08", "J", "Conn_LCD_1x08", "1x8 header for the Waveshare 1.9inch LCD module cable (pin order per silkscreen).",
        ref_at=(-2.54, 12.7), val_at=(-2.54, -12.7))
s.rect(-2.54, 10.16, 10.16, -10.16)
# J2 stands beside U1's west row: pins 1-5 sit level with U1 pins 20-24 (GP3 GP2 GND GP1 GP0), so those
# five connect straight across. RST, BL and VCC arrive from below, through the space between U1's rows.
# The LCD cable has separate DuPont ends, plugged per the silkscreen labels.
for i, nm in enumerate(["DIN", "CLK", "GND", "CS", "DC", "RST", "BL", "VCC"]):
    s.pin(i + 1, nm, "passive", -5.08, 8.89 - G * i, 0)
s.footprint = "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical"
SYMS["LCDH"] = s

two_pin("R", "R", "R", "Resistor, axial 1/8 W (DIN0204), mounted vertically.",
        [rect_g(-1.016, 2.54, 1.016, -2.54)],
        "Resistor_THT:R_Axial_DIN0204_L3.6mm_D1.6mm_P2.54mm_Vertical")
two_pin("C", "C", "C", "Ceramic disc capacitor, 2.5 mm pitch.",
        [poly([(-2.032, 0.508), (2.032, 0.508)], 0.4), poly([(-2.032, -0.508), (2.032, -0.508)], 0.4),
         poly([(0, 2.54), (0, 0.508)]), poly([(0, -2.54), (0, -0.508)])], "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P2.50mm")
two_pin("CP", "C_Polarized", "C", "Electrolytic capacitor, 6.3 mm, 2.5 mm pitch.",
        [poly([(-2.032, 0.508), (2.032, 0.508)], 0.4), poly([(-2.032, -0.508), (2.032, -0.508)], 0.4),
         poly([(0, 2.54), (0, 0.508)]), poly([(0, -2.54), (0, -0.508)]), poly([(-1.27, 1.524), (-0.254, 1.524)]),
         poly([(-0.762, 2.032), (-0.762, 1.016)])], "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm")
# LED / diodes: pin 1 = K (bottom), pin 2 = A (top) so current flows downwards
for key, name, desc, fp in (("DS", "D_Schottky_V", "Schottky diode DO-41 (1N5817).", "Diode_THT:D_DO-41_SOD81_P10.16mm_Horizontal"),
                            ("DSW", "D_Small_V", "Signal diode DO-35 (1N4148).", "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal")):
    s = Sym(name, "D", name, desc, hide_pin_names=True, ref_at=(3.81, 1.27), val_at=(3.81, -1.27))
    s.gfx += [poly([(-1.27, 1.27), (1.27, 1.27), (0, -1.27), (-1.27, 1.27)], 0.254),
              poly([(-1.27, -1.27), (1.27, -1.27)], 0.254), poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, -1.27)])]
    s.pin("2", "A", "passive", 0, 5.08, 270)
    s.pin("1", "K", "passive", 0, -5.08, 90)
    s.footprint = fp
    SYMS[key] = s
two_pin("SW", "SW_Push", "SW", "Tactile switch 6x6 mm.",
        [poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, -1.27)]), poly([(-1.016, 1.27), (-1.016, -1.27)]),
         poly([(-1.524, 0), (-2.54, 0)]), poly([(-2.54, 1.016), (-2.54, -1.016)])],
        "Button_Switch_THT:SW_PUSH_6mm_H13mm")
two_pin("BZ", "Buzzer_Active", "BZ", "Active buzzer, 3-5 V, 12 mm, 7.6 mm pin spacing.",
        [rect_g(-2.54, 2.54, 2.032, -2.54), poly([(2.032, 1.524), (3.302, 2.54), (3.302, -2.54), (2.032, -1.524)])],
        "Buzzer_Beeper:Buzzer_12x9.5RM7.6", names=("+", "-"))
s = Sym("SW_SPDT", "SW", "SW_SPDT", "Slide switch SPDT, right-angle THT (C&K OS102011MA1Q).", ref_at=(3.81, 3.81), val_at=(3.81, -3.81))
s.gfx += [poly([(-2.54, 0), (1.778, 1.524)]), "(circle (center -2.54 0) (radius 0.508) (stroke (width 0) (type default)) (fill (type none)))"]
s.pin("2", "C", "passive", -5.08, 0, 0, length=2.54)
s.pin("1", "A", "passive", 5.08, 2.54, 180, length=2.54)
s.pin("3", "B", "passive", 5.08, -2.54, 180, length=2.54)
s.footprint = "Button_Switch_THT:SW_Slide_SPDT_Angled_CK_OS102011MA1Q"
SYMS["SPDT"] = s
s = Sym("Q_NPN_EBC", "Q", "2N3904", "NPN transistor TO-92 (1 = E, 2 = B, 3 = C).",
        ref_at=(5.08, 1.27), val_at=(5.08, -1.27))
s.gfx += [poly([(0.635, 1.905), (0.635, -1.905)], 0.4), poly([(0.635, 0.635), (2.54, 2.54)]),
          poly([(0.635, -0.635), (2.54, -2.54)]),
          poly([(1.778, -2.286), (2.54, -2.54), (2.286, -1.778), (1.778, -2.286)], fill="outline"),
          "(circle (center 1.27 0) (radius 2.8194) (stroke (width 0.254) (type default)) (fill (type none)))"]
s.pin("2", "B", "passive", -5.08, 0, 0, length=5.715)
s.pin("1", "E", "passive", 2.54, -5.08, 90, length=2.54)
s.pin("3", "C", "passive", 2.54, 5.08, 270, length=2.54)
s.footprint = "Package_TO_SOT_THT:TO-92_Inline_Wide"
SYMS["Q"] = s
# LM4040-2.0 shunt reference, TO-92 (TI LP package: 1 = must float or tie to anode, 2 = cathode, 3 = anode)
s = Sym("LM4040_TO92", "U", "LM4040-2.0", "2.048 V shunt voltage reference, TO-92 (e.g. LM4040C20ILP).",
        ref_at=(3.81, 2.54), val_at=(3.81, -2.54))
s.gfx += [poly([(-1.27, -1.27), (1.27, -1.27)], 0.254), poly([(-1.27, -1.27), (0, 1.27), (1.27, -1.27)], 0.254),
          poly([(-1.27, 1.27), (1.27, 1.27), (1.27, 0.762)], 0.254), poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, -1.27)])]
s.pin("2", "K", "passive", 0, 5.08, 270)
s.pin("3", "A", "passive", 0, -5.08, 90)
s.pin("1", "NC_A", "passive", -2.54, -5.08, 90)
s.footprint = "Package_TO_SOT_THT:TO-92_Inline_Wide"
SYMS["VREF"] = s
s = Sym("Conn_Wire_2", "J", "Conn_Wire_2", "2 plated holes for the TP4056 module output wires (1 = +, 2 = -).",
        ref_at=(-2.54, 5.08), val_at=(-2.54, -5.08))
s.rect(-2.54, 2.54, 5.08, -2.54)
s.pin("1", "OUT+", "passive", -5.08, 1.27, 0)
s.pin("2", "OUT-", "passive", -5.08, -1.27, 0)
s.footprint = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
SYMS["W2"] = s
s = Sym("MountingHole", "H", "MountingHole", "M3 mounting hole.", ref_at=(2.54, 0.635), val_at=(2.54, -1.905))
s.gfx.append("(circle (center 0 0) (radius 1.27) (stroke (width 0.254) (type default)) (fill (type none)))")
s.footprint = "MountingHole:MountingHole_3.2mm_M3"
s.in_bom = False
SYMS["Hole"] = s

# =============================================================================
# Sheet 1: power, controller, UI
# =============================================================================
ROOT, SUB_SHEET, SUB_FILE = gk.U(), gk.U(), gk.U()
S1 = Sheet(f"/{ROOT}")
S1.sheet_tag = "1"
L = S1.stub_label


def side_power(sh, p, key, side):
    e = (p[0] - G if side == "L" else p[0] + G, p[1])
    sh.wire(p, e)
    rot = (270 if side == "L" else 90) if key == "GND" else (90 if side == "L" else 270)
    sh.power(key, *e, rot=rot)


def cap_to_gnd(sh, ref, x, y, net, value):
    """Vertical capacitor at x, top pin labelled `net`, bottom pin to GND."""
    c = sh.place("C", ref, x, y, value=value)
    sh.wire(c["1"], (x, y - 7.62)); sh.label(net, (x, y - 7.62), 0)
    sh.stub_power(c["2"], "GND", "D")
    return c


# ---- battery input from the TP4056 module, power switch, VSYS diode, battery sense ---------------
# The TP4056 USB-C module (charger + DW01 protection) holds the LiPo on its B+/B- pads; its OUT+/OUT-
# (the protected battery) are wired to J3. SW1 switches the battery to VSYS through D1, which stops
# USB 5 V on the RP2350-ETH (while flashing) from back-feeding the LiPo.
j3 = S1.place("W2", "J3", 30.48, 63.5, value="TP4056 OUT")
S1.wire(j3["OUT+"], (22.86, j3["OUT+"][1])); S1.label("VBAT", (22.86, j3["OUT+"][1]), 180)
S1.wire(j3["OUT-"], (22.86, j3["OUT-"][1])); S1.wire((22.86, j3["OUT-"][1]), (22.86, 71.12)); S1.power("GND", 22.86, 71.12)
S1.wire((22.86, 71.12), (15.24, 71.12)); S1.power("PWR_FLAG", 15.24, 71.12)
S1.wire((22.86, j3["OUT+"][1]), (22.86, 55.88)); S1.power("PWR_FLAG", 22.86, 55.88)
sw1 = S1.place("SPDT", "SW1", 50.8, 132.08, value="POWER")
L(sw1["C"], "VBAT", "L")
L(sw1["A"], "VBAT_SW", "R")
S1.nc(sw1["B"])
d1 = S1.place("DS", "D1", 83.82, 137.16, value="1N5817")
S1.wire(d1["2"], (83.82, 129.54)); S1.label("VBAT_SW", (83.82, 129.54), 0)
S1.wire(d1["1"], (83.82, 147.32)); S1.label("VSYS", (83.82, 147.32), 0)
c2 = S1.place("CP", "C2", 71.12, 160.02, value="47uF 10V")
S1.wire(c2["1"], (71.12, 152.4)); S1.label("VSYS", (71.12, 152.4), 0)
S1.stub_power(c2["2"], "GND", "D")
r1 = S1.place("R", "R1", 101.6, 132.08, value="100k")
r2 = S1.place("R", "R2", 101.6, 147.32, value="100k")
c1 = S1.place("C", "C1", 114.3, 147.32, value="100n")
S1.wire(r1["1"], (101.6, 124.46)); S1.label("VBAT_SW", (101.6, 124.46), 0)
S1.wire(r1["2"], (101.6, 139.7)); S1.wire((101.6, 139.7), r2["1"])
S1.wire((101.6, 139.7), (114.3, 139.7)); S1.wire((114.3, 139.7), c1["1"])
S1.wire((114.3, 139.7), (124.46, 139.7)); S1.label("VBAT_SENSE", (124.46, 139.7), 0)
S1.stub_power(r2["2"], "GND", "D"); S1.stub_power(c1["2"], "GND", "D")
for xy in ((101.6, 139.7), (114.3, 139.7)):
    S1.items.append(f"(junction (at {n(xy[0])} {n(xy[1])}) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")

# ---- 2.048 V reference on ADC2: measures the real 3.3 V rail (it sags with the battery below ~3.7 V) ----
r7 = S1.place("R", "R7", 134.62, 91.44, value="4.7k")
u4 = S1.place("VREF", "U4", 134.62, 109.22, value="LM4040-2.0")
S1.wire(r7["1"], (134.62, 83.82)); S1.power("+3V3", 134.62, 83.82)
S1.wire(r7["2"], u4["K"])
S1.wire((134.62, 101.6), (142.24, 101.6)); S1.label("VREF_2V048", (142.24, 101.6), 0)
S1.items.append(f"(junction (at 134.62 101.6) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")
S1.stub_power(u4["A"], "GND", "D")
S1.wire(u4["NC_A"], (132.08, 116.84)); S1.wire((132.08, 116.84), (134.62, 116.84))

# ---- buzzer --------------------------------------------------------------------------
bz = S1.place("BZ", "BZ1", 152.4, 134.62, value="Buzzer 3-5V active")
d2 = S1.place("DSW", "D2", 142.24, 134.62, value="1N4148")
q1 = S1.place("Q", "Q1", 149.86, 152.4)
r3 = S1.place("R", "R3", 134.62, 162.56, value="1k")
r4 = S1.place("R", "R4", 134.62, 177.8, value="10k")
S1.wire(bz["+"], (152.4, 127.0)); S1.label("VSYS", (152.4, 124.46), 0); S1.wire((152.4, 127.0), (152.4, 124.46))
S1.wire(d2["1"], (142.24, 127.0)); S1.wire((142.24, 127.0), (152.4, 127.0))       # D2 K -> VSYS
S1.wire(bz["-"], (152.4, 142.24)); S1.wire((152.4, 142.24), q1["C"])
S1.wire(d2["2"], (142.24, 142.24)); S1.wire((142.24, 142.24), (152.4, 142.24))   # D2 A -> collector
S1.stub_power(q1["E"], "GND", "D")
S1.wire(q1["B"], (134.62, 152.4)); S1.wire((134.62, 152.4), r3["1"])
S1.wire(r3["2"], (134.62, 170.18)); S1.wire((134.62, 170.18), r4["1"])
S1.wire((134.62, 170.18), (127.0, 170.18)); S1.label("BUZZER", (127.0, 170.18), 180)
S1.stub_power(r4["2"], "GND", "D")
for xy in ((152.4, 127.0), (152.4, 142.24), (134.62, 170.18)):
    S1.items.append(f"(junction (at {n(xy[0])} {n(xy[1])}) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")

# ---- U1 RP2350-ETH ----------------------------------------------------------------------
u1 = S1.place("RP", "U1", 241.3, 63.5, value="Waveshare RP2350-ETH")
L(u1["VSYS"], "VSYS", "L")
for pn, side in (("3", "L"), ("8", "L"), ("17", "R"), ("22", "R")):
    side_power(S1, u1[pn], "GND", side)
side_power(S1, u1["3V3(OUT)"], "+3V3", "L")
L(u1["GP26/ADC0"], "VBAT_SENSE", "L")
L(u1["GP27/ADC1"], "BUZZER", "L")
L(u1["GP22"], "LCD_BL", "L")
L(u1["GP28/ADC2"], "VREF_2V048", "L")
for nm in ("VBUS", "3V3_EN", "ADC_VREF", "RUN"):
    S1.nc(u1[nm])
for gp, net in (("GP0", "LCD_DC"), ("GP1", "LCD_CS"), ("GP2", "LCD_SCK"), ("GP3", "LCD_MOSI"),
                ("GP6", "LCD_RST"), ("GP7", "BTN_UP"), ("GP8", "BTN_NEXT"), ("GP9", "BTN_START")):
    L(u1[gp], net, "R")
S1.stub_label(u1["GP4"], "I2C_SDA", "R", glob=True)
S1.stub_label(u1["GP5"], "I2C_SCL", "R", glob=True)

# ---- LCD header, buttons ---------------------------------------------------------------
lcd = S1.place("LCDH", "J2", 330.2, 58.42, value="LCD 1.9in")
side_power(S1, lcd["VCC"], "+3V3", "L")
side_power(S1, lcd["GND"], "GND", "L")
for pin, net in (("DIN", "LCD_MOSI"), ("CLK", "LCD_SCK"), ("CS", "LCD_CS"), ("DC", "LCD_DC"),
                 ("RST", "LCD_RST"), ("BL", "LCD_BL")):
    L(lcd[pin], net, "L")
for i, (ref, net, val) in enumerate((("SW2", "BTN_UP", "UP"), ("SW3", "BTN_NEXT", "NEXT"),
                                     ("SW4", "BTN_START", "START"))):
    x = 312.42 + i * 20.32
    b = S1.place("SW", ref, x, 104.14, value=val)
    S1.wire(b["1"], (x, 96.52)); S1.label(net, (x, 96.52), 0)
    S1.stub_power(b["2"], "GND", "D")
for i in range(4):
    S1.place("Hole", f"H{i + 1}", 312.42 + i * 12.7, 132.08)

# sheet symbol
SX, SY, SW_, SH = 205.74, 132.08, 50.8, 15.24
S1.items.append(
    f'(sheet (at {n(SX)} {n(SY)}) (size {n(SW_)} {n(SH)}) (fields_autoplaced)\n'
    f'  (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000))\n  (uuid {SUB_SHEET})\n'
    f'  (property "Sheetname" "Inputs" (at {n(SX)} {n(SY - 0.7)} 0) {eff("left bottom")})\n'
    f'  (property "Sheetfile" "inputs.kicad_sch" (at {n(SX)} {n(SY + SH + 0.6)} 0) {eff("left top")})\n'
    f'  (instances (project {q(PROJECT)} (path "/{ROOT}" (page "2"))))\n)')
S1.text("Sheet 2: J1 DRC16 wire pads,\n2x MCP23017 modules (0x27, 0x26), I2C pull-ups.", SX, SY + SH + 5.08)

S1.text("RELAYBOX TESTER PCB - NOTES", 20.32, 200.66, size=1.778, bold=True)
S1.text("1. Through-hole parts only. Plug-in modules: U1 RP2350-ETH, U2/U3 Waveshare MCP23017 boards, and a TP4056\n"
        "   USB-C charger module (off-board, wired to J3) that holds a 1-cell 3.7 V LiPo on its B+/B- pads.\n"
        "2. SW1 switches the battery to VSYS through D1 (1N5817); D1 stops USB 5 V on the RP2350-ETH from back-feeding\n"
        "   the LiPo. The RP2350-ETH's ME6217 LDO makes 3.3 V from VSYS (3.0-4.2 V).\n"
        "3. BZ1 is an active buzzer rated 3-5 V (runs from the battery voltage).\n"
        "   U4 (2.048 V) on GP28/ADC2 lets the firmware measure the 3.3 V ADC reference, which sags at low battery.\n"
        "4. Two-layer board made by JLCPCB, through-hole parts only, GND pour on both layers.\n"
        "   U1 stands with GP0-GP9 facing the board so every signal leaves on its own lane; GP22 drives the\n"
        "   backlight and GP7-GP9 the buttons. GPIO use matches firmware/src/pins.h.", 20.32, 205.74)

# =============================================================================
# Sheet 2: inputs
# =============================================================================
S2 = Sheet(f"/{ROOT}/{SUB_SHEET}")
S2.sheet_tag = "2"
pin_net = {}
for r, (c, o) in gk.J2_MAP.items():
    pin_net[c] = ("COM", r); pin_net[o] = ("NO", r)
assert len(pin_net) == 64
unused = sorted(set(range(1, 71)) - set(pin_net))
j1 = S2.place("J70", "J1", 63.5, 139.7, value="DRC16 wire pads")
BUS_X = {"L": 38.1, "R": 88.9}
bus_pts = {"L": [], "R": []}
for pnum in range(1, 71):
    p = j1[str(pnum)]
    side = "L" if pnum <= 35 else "R"
    if pnum not in pin_net:
        S2.nc(p)
    elif pin_net[pnum][0] == "COM":
        e = (BUS_X[side], p[1]); S2.wire(p, e); bus_pts[side].append(e)
    else:
        S2.stub_label(p, f"R{pin_net[pnum][1]}_NO", side)
for side, pts in bus_pts.items():
    pts.sort(key=lambda t: t[1])
    for a, b in zip(pts, pts[1:]):
        S2.wire(a, b)
    for pt in pts[1:-1]:
        S2.items.append(f"(junction (at {n(pt[0])} {n(pt[1])}) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")
    last = pts[-1]
    S2.wire(last, (last[0], last[1] + 5.08)); S2.power("GND", last[0], last[1] + 5.08)
    S2.text("COM bus", last[0] - 2.54, pts[0][1] - 5.08)

for ref, (mx, my), addr, jumpers, base in (("U2", (238.76, 66.04), "0x27", "all open", 0),
                                           ("U3", (238.76, 152.4), "0x26", "A0 shorted", 16)):
    u = S2.place("MCPMOD", ref, mx, my, value=f"MCP23017 module @{addr}")
    # power through the I2C header only: the module ties its VCC/GND pins together, so the IO-header
    # VCC/GND pins stay unconnected: the module is powered through its I2C header (pins 21/22)
    side_power(S2, u["21"], "+3V3", "L")
    side_power(S2, u["22"], "GND", "L")
    for pn in ("1", "11", "2", "12"):
        S2.nc(u[pn])
    S2.stub_label(u["SCL"], "I2C_SCL", "L", glob=True)
    S2.stub_label(u["SDA"], "I2C_SDA", "L", glob=True)
    for p in ("INTA", "INTB"):
        S2.nc(u[p])
    for i in range(8):
        S2.stub_label(u[f"GPA{i}"], f"R{base + i + 1}_NO", "R")
        S2.stub_label(u[f"GPB{i}"], f"R{base + 9 + i}_NO", "R")
    S2.text(f"I2C address {addr}: module jumpers A0-A2 {jumpers}", mx - 7.62, my + 30.48)
for ref, net, x in (("R5", "I2C_SDA", 300.99), ("R6", "I2C_SCL", 313.69)):
    r = S2.place("R", ref, x, 50.8, value="4.7k")
    S2.wire(r["1"], (x, 43.18)); S2.power("+3V3", x, 43.18)
    S2.wire(r["2"], (x, 63.5)); S2.glabel(net, (x, 63.5), 0)

src = {r: (kk, ch) for kk, lst in gk.R_OUT.items() for ch, r in enumerate(lst, 1)}
table = "Relay  Box CH   COM  NO   Input\n" + "\n".join(
    f"R{r:<5} {src[r][0]} CH{src[r][1]:<3} {gk.J2_MAP[r][0]:<4} {gk.J2_MAP[r][1]:<4} "
    f"{'U2' if r <= 16 else 'U3'} {('GPA' if (r - 1) % 16 < 8 else 'GPB')}{(r - 1) % 8}" for r in range(1, 33))
S2.text("J1 WIRE PADS = DRC16-70S PIN NUMBERS", 20.32, 50.8, size=1.778, bold=True)
S2.text("Solder a wire from pad n to DRC16-70S pin n (64 wires).\n"
        f"Pads {', '.join(map(str, unused))} unused.", 20.32, 55.88)
S2.text(table, 274.32, 109.22)



# =============================================================================
# Project footprints (Tester.pretty)
# =============================================================================
def fp_header(name, descr):
    return [f'(footprint "{name}" (version 20240108) (generator "generate_pcb_schematic")', '  (layer "F.Cu")',
            f'  (descr "{descr}")', '  (attr through_hole)',
            '  (property "Reference" "REF**" (at 0 -4 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))',
            f'  (property "Value" "{name}" (at 0 -6 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))']


def fp_line(x0, y0, x1, y1, layer, w=0.12):
    return f'  (fp_line (start {n(x0)} {n(y0)}) (end {n(x1)} {n(y1)}) (stroke (width {w}) (type solid)) (layer "{layer}"))'


def fp_rect(x0, y0, x1, y1, layer, w=0.12):
    return [fp_line(x0, y0, x1, y0, layer, w), fp_line(x1, y0, x1, y1, layer, w),
            fp_line(x1, y1, x0, y1, layer, w), fp_line(x0, y1, x0, y0, layer, w)]


def fp_text(s, x, y, layer="F.SilkS", size=0.8, rot=0):
    return (f'  (fp_text user "{s}" (at {n(x)} {n(y)} {rot}) (layer "{layer}") '
            f'(effects (font (size {size} {size}) (thickness {n(size * 0.15)}))))')


def fp_pad(num, x, y, size=1.7, drill=1.0, shape="circle"):
    return (f'  (pad "{num}" thru_hole {shape} (at {n(x)} {n(y)}) (size {size} {size}) (drill {drill}) '
            f'(layers "*.Cu" "*.Mask"))')


def write_footprints():
    os.makedirs(os.path.join(OUT, "Tester.pretty"), exist_ok=True)
    # RP2350-ETH on 2x 1x12 sockets. Pin 1 at the origin, pins run +Y; RJ45 end is at +Y.
    # Module: 21.5 x 47 mm, pin rows 17.78 mm apart, first pins 2.3 mm from the USB end,
    # RJ45 end 17 mm past the last pins (measured from the Waveshare pinout drawing).
    L_ = fp_header("RP2350-ETH_Socket", "Waveshare RP2350-ETH on two 1x12 2.54 mm sockets, rows 17.78 mm apart; RJ45 at +Y end")
    for i in range(12):
        L_.append(fp_pad(i + 1, 0, i * 2.54, shape="rect" if i == 0 else "circle"))
        L_.append(fp_pad(24 - i, 17.78, i * 2.54))
    x0, x1, y0, y1 = -1.86, 19.64, -2.3, 27.94 + 17.0
    L_ += fp_rect(x0, y0, x1, y1, "F.Fab", 0.1)    # outline on Fab only: the RJ45 end overhangs the board edge
    L_ += [fp_line(-1.6, -1.6, 1.6, -1.6, "F.SilkS"), fp_line(-1.6, -1.6, -1.6, 1.6, "F.SilkS")]  # pin-1 corner
    L_ += fp_rect(x0 - 0.25, y0 - 0.25, x1 + 0.25, y1 + 0.25, "F.CrtYd", 0.05)
    L_ += fp_rect(1.5, 30.5, 16.3, y1, "F.Fab", 0.1)   # RJ45 body
    L_.append(fp_text("RJ45", 8.89, 38, size=1.2))
    L_.append(fp_text("USB", 8.89, -1.0, size=1.0))
    L_.append(fp_text("RP2350-ETH", 8.89, 14, size=1.2, layer="F.Fab"))
    L_.append(")")
    open(os.path.join(OUT, "Tester.pretty", "RP2350-ETH_Socket.kicad_mod"), "w").write("\n".join(L_) + "\n")

    # Waveshare MCP23017 IO Expansion Board, plugged in upside down (component side facing the carrier).
    # Measured from Waveshare's dimension drawing, module seen from its component side, origin at its
    # top-left corner: 38 x 23 mm; PB header (VCC, GND, PB7..PB0) at y 1.34, PA header (VCC, GND, PA0..PA7)
    # at y 21.66, first pins 5.96 mm from the left edge, 2.54 mm pitch; I2C pads at x 1.33, y 17.85 (VCC,
    # square) up to 5.15 (INTB). Upside down it is mirrored left-right: X = 19 - x, Y = y - 11.5.
    # Courtyard only around the pin strips: low parts may sit under the module, which is
    # about 11 mm above the carrier on 8.5 mm sockets.
    L_ = fp_header("Waveshare_MCP23017_Module_Inverted",
                   "Waveshare MCP23017 IO Expansion Board upside down on 2x 1x10 + 1x6 2.54 mm sockets")
    def mx_(x): return 19 - x
    for k in range(10):
        X = mx_(5.96 + 2.54 * k)
        L_.append(fp_pad(1 + k, X, 1.34 - 11.5))
        L_.append(fp_pad(11 + k, X, 21.66 - 11.5))
    for j, y in enumerate((17.85, 15.31, 12.77, 10.23, 7.69, 5.15)):
        L_.append(fp_pad(21 + j, mx_(1.33), y - 11.5, shape="rect" if j == 0 else "circle"))
    L_ += fp_rect(-19, -11.5, 19, 11.5, "F.Fab", 0.1)
    L_ += fp_rect(-19, -11.5, -11, 11.5, "F.Fab", 0.1)            # PH2.0 socket end (faces the carrier)
    L_.append(fp_text("PH2.0", -15, 0, layer="F.Fab", size=1.0, rot=90))
    L_.append(fp_text("MCP23017 module, parts down", 0, 0, layer="F.Fab", size=1.0))
    xa, xb = mx_(5.96 + 2.54 * 9) - 1.5, mx_(5.96) + 1.5
    for yy in (1.34 - 11.5, 21.66 - 11.5):
        L_ += fp_rect(xa, yy - 1.5, xb, yy + 1.5, "F.CrtYd", 0.05)
        L_ += fp_rect(xa + 0.2, yy - 1.3, xb - 0.2, yy + 1.3, "F.SilkS", 0.12)
    L_ += fp_rect(mx_(1.33) - 1.5, 5.15 - 11.5 - 1.5, mx_(1.33) + 1.5, 17.85 - 11.5 + 1.5, "F.CrtYd", 0.05)
    L_ += fp_rect(mx_(1.33) - 1.3, 5.15 - 11.5 - 1.3, mx_(1.33) + 1.3, 17.85 - 11.5 + 1.3, "F.SilkS", 0.12)
    L_.append(fp_text("I2C", mx_(1.33) + 2.6, 0, size=0.8, rot=90))
    L_.append(fp_text("PB", 0, 1.34 - 11.5 - 2.2, size=0.8))
    L_.append(fp_text("PA", 0, 21.66 - 11.5 + 2.2, size=0.8))
    L_.append(")")
    open(os.path.join(OUT, "Tester.pretty", "Waveshare_MCP23017_Module_Inverted.kicad_mod"), "w").write("\n".join(L_) + "\n")

    # DRC16 wire pads. The holes are for hand-soldered wires, so their physical order is free: they are
    # grouped by relay under the module header that reads them (R16-R9 | R8-R1 | R32-R25 | R24-R17),
    # each relay's NO hole above its COM hole, groups 25.4 mm apart.
    # The DRC16 pin number is printed beside every hole; the 6 unused pins sit at the right end.
    L_ = fp_header("DRC16_WirePads_2x35", "70 plated holes for wires to a DRC16-70S, pad n = DRC16 pin n, grouped by relay")
    # Within each group the holes run in the order that lets every NO track reach its module header pin
    # without crossing (the PB/PA headers stand vertically beside the modules).
    groups = [list(range(16, 8, -1)), list(range(8, 0, -1)), list(range(32, 24, -1)), list(range(24, 16, -1))]
    ROW_NO, ROW_COM = 0.0, 6.35
    for g, rel in enumerate(groups):
        for i, r in enumerate(rel):
            x = g * 25.4 + i * 2.54
            com, no = gk.J2_MAP[r]
            first = (g == 0 and i == 0)
            L_.append(fp_pad(no, x, ROW_NO, size=1.6, shape="rect" if first else "circle"))
            L_.append(fp_pad(com, x, ROW_COM, size=1.6))
            L_.append(fp_text(str(no), x, ROW_NO - 2.2, size=0.8, rot=90))
            L_.append(fp_text(str(com), x, ROW_COM + 2.2, size=0.8, rot=90))
        L_.append(fp_text(f"R{max(rel)}-R{min(rel)}  NO", g * 25.4 + 8.89, ROW_NO - 4.6, size=0.9))
        L_.append(fp_text("COM", g * 25.4 + 8.89, ROW_COM + 4.6, size=0.9))
    unused = sorted(set(range(1, 71)) - {p_ for r in range(1, 33) for p_ in gk.J2_MAP[r]})
    for i, pn in enumerate(unused):
        x = 4 * 25.4 + (i % 3) * 2.54
        y = ROW_NO if i < 3 else ROW_COM
        L_.append(fp_pad(pn, x, y, size=1.6))
        L_.append(fp_text(str(pn), x, y - 2.2 if i < 3 else y + 2.2, size=0.8, rot=90))
    L_.append(fp_text("n/c", 4 * 25.4 + 2.54, ROW_COM + 4.6, size=0.9))
    L_ += fp_rect(-1.5, ROW_NO - 5.6, 4 * 25.4 + 2 * 2.54 + 1.5, ROW_COM + 5.6, "F.CrtYd", 0.05)
    L_.append(")")
    open(os.path.join(OUT, "Tester.pretty", "DRC16_WirePads_2x35.kicad_mod"), "w").write("\n".join(L_) + "\n")


def write_sch(fname, file_uuid, sheet, title, c1, root):
    tail = '\n(sheet_instances (path "/" (page "1")))' if root else ""
    txt = (f'(kicad_sch (version 20230121) (generator eeschema)\n(uuid {file_uuid})\n(paper "A3")\n'
           f'{gk.title_block(title, c1, "RelayBox Tester PCB Rev D")}\n{gk.lib_symbols(sheet.used)}\n' +
           "\n".join(sheet.items) + f"{tail}\n)\n")
    open(os.path.join(OUT, fname), "w").write(txt)


def main():
    write_sch(f"{PROJECT}.kicad_sch", ROOT, S1, "RelayBox Tester PCB - Power, Controller, UI",
              "Sheet 1: battery input, power switch, RP2350-ETH, buzzer, buttons, LCD header", True)
    write_sch("inputs.kicad_sch", SUB_FILE, S2, "RelayBox Tester PCB - Inputs",
              "Sheet 2: DRC16 wire pads, 2x MCP23017 modules", False)
    used = S1.used | S2.used
    open(os.path.join(OUT, "Tester.kicad_sym"), "w").write(
        '(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)\n' +
        "\n".join(SYMS[k].sexpr() for k in sorted(used)) + "\n)\n")
    open(os.path.join(OUT, "sym-lib-table"), "w").write(
        '(sym_lib_table\n  (version 7)\n  (lib (name "SuperPi")(type "KiCad")(uri "${KIPRJMOD}/Tester.kicad_sym")'
        '(options "")(descr "RelayBox Tester PCB symbols"))\n)\n')
    open(os.path.join(OUT, "fp-lib-table"), "w").write(
        '(fp_lib_table\n  (version 7)\n  (lib (name "Tester")(type "KiCad")(uri "${KIPRJMOD}/Tester.pretty")'
        '(options "")(descr "RelayBox Tester PCB footprints"))\n)\n')
    write_footprints()
    def nc(name, w, clr=0.2, vd=0.6, vdr=0.3):
        return {"name": name, "clearance": clr, "track_width": w, "via_diameter": vd, "via_drill": vdr,
                "microvia_diameter": 0.3, "microvia_drill": 0.1, "diff_pair_gap": 0.25, "diff_pair_via_gap": 0.25,
                "diff_pair_width": 0.2, "wire_width": 6, "bus_width": 12, "line_style": 0,
                "pcb_color": "rgba(0, 0, 0, 0.000)", "schematic_color": "rgba(0, 0, 0, 0.000)"}
    # sheet-level labels get a "/" prefix in KiCad net names; +5V/+3V3/GND are global power nets
    power_nets = ["/VBAT", "/VBAT_SW", "/VSYS"]
    net_settings = {
        # Two-layer board made by JLCPCB (plated holes, solder mask): 0.3 mm signal tracks, 0.2 mm gaps,
        # 0.7 / 0.35 mm vias, all comfortably inside their standard process.
        "classes": [nc("Default", 0.3, 0.2, 0.7, 0.35), nc("Power", 0.8, 0.25, 0.8, 0.4), nc("Supply", 0.5, 0.2, 0.7, 0.35)],
        "meta": {"version": 3},
        "netclass_patterns": [{"netclass": "Power", "pattern": p_} for p_ in power_nets] +
                             [{"netclass": "Supply", "pattern": p_} for p_ in ("+3V3", "GND")],
    }
    pro = {"board": {"design_settings": {"rules": {"min_clearance": 0.2, "min_track_width": 0.2,
                                                   "min_via_diameter": 0.6, "min_through_hole_diameter": 0.3,
                                                   "min_via_annular_width": 0.13, "min_hole_to_hole": 0.5,
                                                   "min_copper_edge_clearance": 0.3,
                                                   "min_resolved_spokes": 2}}},
           "net_settings": net_settings, "boards": [], "cvpcb": {"equivalence_files": []},
           "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
           "meta": {"filename": f"{PROJECT}.kicad_pro", "version": 1},
           "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
           "sheets": [[ROOT, "Root"], [SUB_SHEET, "Inputs"]], "text_variables": {}}
    json.dump(pro, open(os.path.join(OUT, f"{PROJECT}.kicad_pro"), "w"), indent=2)
    print("wrote RelayBox Tester PCB schematic + footprints")


if __name__ == "__main__":
    main()
