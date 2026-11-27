#!/usr/bin/env python3
"""Generate the RelayBox Tester KiCad schematic (hand-wired modules, no PCB).

Sheet 1: RP2350-ETH controller, battery/charger/power, 2x MCP23017, 1.9" LCD, buttons, buzzer.
Sheet 2: J1 DRC16-70S test connector (mates with the RelayBox DRC16-70P) + series resistor packs.

All 32 COM pins are tied to GND; each NO pin goes through 1 k to an MCP23017 input (pull-up on).
A closed relay pulls its NO pin LOW.

Reuses the symbol/schematic helpers from ../../RelayBox/hardware/generate_kicad.py.
Run:  python3 generate_tester.py
"""
import json
import os
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "RelayBox", "hardware"))
import generate_kicad as gk  # noqa: E402
from generate_kicad import Sym, Sheet, SYMS, q, n, eff, G  # noqa: E402

gk.PROJECT = PROJECT = "RelayBoxTester"
gk.REV = "A"
gk._NS = uuid.UUID("3f6a1e52-9b0c-4d7e-8a11-7e57e5d0b0c5")
gk._cnt[0] = 0
OUT = HERE

# =============================================================================
# Symbols
# =============================================================================
# ---- Waveshare RP2350-ETH (24 castellated pins; numbered like a Pico: left side top->bottom = 1-12,
#      right side bottom->top = 13-24)
s = Sym("RP2350-ETH", "U", "RP2350-ETH",
        "Waveshare RP2350-ETH: RP2350A + CH9120 UART-to-Ethernet (on GP17-GP21), RGB LED on GP25.",
        ref_at=(-15.24, 19.05), val_at=(2.54, -19.05))
s.rect(-15.24, 16.51, 15.24, -16.51)
left = [("VBUS", "passive"), ("VSYS", "passive"), ("GND", "power_in"), ("3V3_EN", "input"),
        ("3V3(OUT)", "power_out"), ("ADC_VREF", "passive"), ("GP28/ADC2", "bidirectional"), ("AGND", "passive"),
        ("GP27/ADC1", "bidirectional"), ("GP26/ADC0", "bidirectional"), ("RUN", "input"),
        ("GP22", "bidirectional")]
right = [("GP0", "bidirectional"), ("GP1", "bidirectional"), ("GND", "passive"), ("GP2", "bidirectional"),
         ("GP3", "bidirectional"), ("GP4", "bidirectional"), ("GP5", "bidirectional"), ("GND", "passive"),
         ("GP6", "bidirectional"), ("GP7", "bidirectional"), ("GP8", "bidirectional"), ("GP9", "bidirectional")]
for i, (nm, typ) in enumerate(left):
    s.pin(i + 1, nm, typ, -17.78, 13.97 - G * i, 0)
for i, (nm, typ) in enumerate(right):
    s.pin(24 - i, nm, typ, 17.78, 13.97 - G * i, 180)
SYMS["RP"] = s

# ---- Waveshare 1.9" LCD module (ST7789V2, 170x320, SPI)
s = Sym("LCD_1.9in_ST7789", "DS", "LCD_1.9in_ST7789", "Waveshare 1.9inch LCD module, ST7789V2 170x320, SPI.",
        ref_at=(-2.54, 12.7), val_at=(-2.54, -12.7))
s.rect(-2.54, 10.16, 15.24, -10.16)
for i, nm in enumerate(["VCC", "GND", "DIN", "CLK", "CS", "DC", "RST", "BL"]):
    s.pin(i + 1, nm, "power_in" if nm in ("VCC", "GND") else "input", -5.08, 8.89 - G * i, 0)
SYMS["LCD"] = s

# ---- IP5306-type 18650 charger / 5 V boost module (USB-C input on the module)
s = Sym("IP5306_Module", "M", "IP5306_Charger_Boost", "Li-ion charger + 5 V boost module (IP5306), USB-C charging.",
        ref_at=(-10.16, 8.89), val_at=(-10.16, -8.89))
s.rect(-10.16, 6.35, 10.16, -6.35)
s.pin(1, "BAT+", "passive", -12.7, 2.54, 0)
s.pin(2, "GND", "passive", -12.7, -2.54, 0)
s.pin(3, "5V_OUT", "power_out", 12.7, 2.54, 180)
s.pin(4, "GND", "passive", 12.7, -2.54, 180)
s.text("USB-C charge in", 0, 0)
SYMS["CHG"] = s


def two_pin(key, name, ref, desc, gfx, p1="1", p2="2", vertical=False, names=("~", "~")):
    s = Sym(name, ref, name, desc, hide_pin_names=names == ("~", "~"), ref_at=(3.81, 1.27), val_at=(3.81, -1.27))
    for g in gfx:
        s.gfx.append(g) if g.startswith("(") else None
    s.pin(p1, names[0], "passive", 0, 5.08, 270)
    s.pin(p2, names[1], "passive", 0, -5.08, 90)
    SYMS[key] = s
    return s


def poly(pts, w=0.254, fill="none"):
    p = " ".join(f"(xy {n(x)} {n(y)})" for x, y in pts)
    return f"(polyline (pts {p}) (stroke (width {n(w)}) (type default)) (fill (type {fill})))"


def rect_g(x0, y0, x1, y1, w=0.254, fill="none"):
    return f"(rectangle (start {n(x0)} {n(y0)}) (end {n(x1)} {n(y1)}) (stroke (width {n(w)}) (type default)) (fill (type {fill})))"


two_pin("R", "R", "R", "Resistor.", [rect_g(-1.016, 2.54, 1.016, -2.54)])
two_pin("C", "C", "C", "Capacitor.", [poly([(-2.032, 0.508), (2.032, 0.508)], 0.4), poly([(-2.032, -0.508), (2.032, -0.508)], 0.4),
                                       poly([(0, 2.54), (0, 0.508)]), poly([(0, -2.54), (0, -0.508)])])
two_pin("BT", "Battery_Cell", "BT", "Li-ion 18650 cell (protected).",
        [poly([(-2.54, 1.27), (2.54, 1.27)], 0.5), poly([(-1.27, 0.254), (1.27, 0.254)], 0.5),
         poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, 0.254)]), poly([(1.27, 3.302), (2.286, 3.302)]),
         poly([(1.778, 3.81), (1.778, 2.794)])], names=("+", "-"))
two_pin("SW", "SW_Push", "SW", "Push button, normally open.",
        [poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, -1.27)]), poly([(-1.016, 1.27), (-1.016, -1.27)]),
         poly([(-1.524, 0), (-2.54, 0)]), poly([(-2.54, 1.016), (-2.54, -1.016)])])
two_pin("SPST", "SW_SPST", "SW", "Power switch (slide/toggle).",
        [poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, -1.27)]), poly([(0, -1.27), (-1.524, 1.016)])])
two_pin("BZ", "Buzzer_Active", "BZ", "Active buzzer, 5 V.",
        [rect_g(-2.54, 2.54, 2.032, -2.54), poly([(2.032, 1.524), (3.302, 2.54), (3.302, -2.54), (2.032, -1.524)])],
        names=("+", "-"))

# NPN transistor (S8050 / 2N3904): 1 = E, 2 = B, 3 = C
s = Sym("Q_NPN_EBC", "Q", "S8050", "NPN transistor, TO-92 E-B-C.", ref_at=(5.08, 1.27), val_at=(5.08, -1.27))
s.gfx.append(poly([(0.635, 1.905), (0.635, -1.905)], 0.4))
s.gfx.append(poly([(0.635, 0.635), (2.54, 2.54)]))
s.gfx.append(poly([(0.635, -0.635), (2.54, -2.54)]))
s.gfx.append(poly([(1.778, -2.286), (2.54, -2.54), (2.286, -1.778), (1.778, -2.286)], fill="outline"))
s.gfx.append("(circle (center 1.27 0) (radius 2.8194) (stroke (width 0.254) (type default)) (fill (type none)))")
s.pin(1, "E", "passive", 2.54, -5.08, 90, length=2.54)
s.pin(2, "B", "passive", -5.08, 0, 0, length=5.715)
s.pin(3, "C", "passive", 2.54, 5.08, 270, length=2.54)
SYMS["Q"] = s

# isolated 8-resistor pack, 16 pins: resistor k between pin k and pin 17-k
s = Sym("R_Pack08", "RN", "R_Pack08", "8 isolated resistors (DIP-16 / SIP), resistor k = pin k to pin 17-k.",
        hide_pin_names=True, ref_at=(-2.54, 12.7), val_at=(-2.54, -12.7))
s.rect(-2.54, 10.16, 2.54, -10.16, fill="background")
for k in range(8):
    y = 8.89 - G * k
    s.gfx.append(rect_g(-1.524, y + 0.508, 1.524, y - 0.508, 0.2))
    s.pin(k + 1, "~", "passive", -5.08, y, 0)
    s.pin(16 - k, "~", "passive", 5.08, y, 180)
SYMS["RN"] = s

# DRC16-70S: same 70-pin connector symbol as the RelayBox J2
s = Sym("DRC16_70S", "J", "DRC16_70S", "DRC16 70-pin socket; mates with the RelayBox DRC16-70P (pin n to pin n).",
        hide_pin_names=True, ref_at=(-5.08, 48.26), val_at=(-5.08, -48.26))
s.rect(-5.08, 45.72, 5.08, -45.72)
for i in range(35):
    s.pin(i + 1, "~", "passive", -7.62, 43.18 - G * i, 0)
    s.pin(i + 36, "~", "passive", 7.62, 43.18 - G * i, 180)
SYMS["DRC70S"] = s

for k in SYMS:
    SYMS[k].footprint = ""     # hand-wired modules, no PCB

# =============================================================================
# Sheet 1 - controller
# =============================================================================
ROOT = gk.U()
SUB_SHEET = gk.U()
SUB_FILE = gk.U()
S1 = Sheet(f"/{ROOT}")
S1.sheet_tag = "1"
L = S1.stub_label


def side_power(sheet, p, key, side):
    """Short wire out of a side pin, then a power symbol pointing outwards (keeps the rows below clear)."""
    e = (p[0] - G if side == "L" else p[0] + G, p[1])
    sheet.wire(p, e)
    if key == "GND":
        rot = 270 if side == "L" else 90
    else:
        rot = 90 if side == "L" else 270
    sheet.power(key, *e, rot=rot)

# ---- battery, charger, power switch, VSYS diode -------------------------------
bt = S1.place("BT", "BT1", 30.48, 55.88, value="18650 Li-ion (protected)")
chg = S1.place("CHG", "M1", 63.5, 50.8)
S1.wire(bt["+"], (30.48, 48.26)); S1.wire((30.48, 48.26), chg["BAT+"])
S1.wire(bt["-"], (30.48, 63.5)); S1.power("GND", 30.48, 63.5)
S1.wire((30.48, 63.5), (20.32, 63.5)); S1.power("PWR_FLAG", 20.32, 63.5)
side_power(S1, chg["2"], "GND", "L")
side_power(S1, chg["4"], "GND", "R")
S1.label("VBAT", (30.48, 48.26), 180)
sw1 = S1.place("SPST", "SW1", 88.9, 55.88, value="POWER")
S1.wire(chg["5V_OUT"], (88.9, 48.26)); S1.wire((88.9, 48.26), sw1["1"])
S1.wire(sw1["2"], (88.9, 66.04)); S1.power("+5V", 88.9, 66.04)
S1.wire((88.9, 66.04), (81.28, 66.04)); S1.power("PWR_FLAG", 81.28, 66.04)
d1 = S1.place("D", "D1", 106.68, 66.04, value="SS14")    # K left, A right -> rotate by wiring order
# D1: anode (pin 2, right) from +5V side is wrong way round for left-to-right flow, so feed it from the right
S1.wire((88.9, 66.04), (88.9, 71.12)); S1.wire((88.9, 71.12), (114.3, 71.12)); S1.wire((114.3, 71.12), (114.3, 66.04))
S1.wire((114.3, 66.04), d1["2"])
S1.wire(d1["1"], (100.33, 66.04))
S1.label("VSYS", (100.33, 66.04), 180)
S1.text("Power path: 18650 -> M1 charger/boost (USB-C charging) -> SW1 -> +5V -> D1 -> U1 VSYS.\n"
        "D1 lets USB (VBUS) and the battery feed VSYS without back-feeding each other.", 20.32, 78.74)

# ---- battery sense ------------------------------------------------------------
r1 = S1.place("R", "R1", 40.64, 104.14, value="100k")
r2 = S1.place("R", "R2", 40.64, 119.38, value="100k")
c1 = S1.place("C", "C1", 53.34, 119.38, value="100n")
S1.wire(r1["1"], (40.64, 96.52)); S1.label("VBAT", (40.64, 96.52), 0)
S1.wire(r1["2"], (40.64, 111.76)); S1.wire((40.64, 111.76), r2["1"])
S1.wire((40.64, 111.76), (53.34, 111.76)); S1.wire((53.34, 111.76), c1["1"])
S1.wire((53.34, 111.76), (63.5, 111.76)); S1.label("VBAT_SENSE", (63.5, 111.76), 0)
S1.stub_power(r2["2"], "GND", "D")
S1.stub_power(c1["2"], "GND", "D")

# ---- buzzer driver ---------------------------------------------------------------
bz = S1.place("BZ", "BZ1", 40.64, 147.32, value="Active buzzer 5V")
d2 = S1.place("D", "D2", 25.4, 147.32, value="1N4148")
q1 = S1.place("Q", "Q1", 38.1, 165.1)
r3 = S1.place("R", "R3", 22.86, 175.26, value="1k")
r4 = S1.place("R", "R4", 22.86, 190.5, value="10k")
S1.wire(bz["+"], (40.64, 139.7)); S1.power("+5V", 40.64, 139.7)
S1.wire(bz["-"], (40.64, 154.94)); S1.wire((40.64, 154.94), q1["C"])
# D2 across the buzzer: cathode (pin 1, left) to +5V, anode (pin 2, right) to the collector
S1.wire(d2["1"], (21.59, 139.7)); S1.wire((21.59, 139.7), (40.64, 139.7))
S1.wire(d2["2"], (29.21, 154.94)); S1.wire((29.21, 154.94), (40.64, 154.94))
S1.stub_power(q1["E"], "GND", "D")
S1.wire(q1["B"], (22.86, 165.1)); S1.wire((22.86, 165.1), r3["1"])
S1.wire(r3["2"], (22.86, 182.88)); S1.wire((22.86, 182.88), r4["1"])
S1.wire((22.86, 182.88), (15.24, 182.88)); S1.label("BUZZER", (15.24, 182.88), 180)
S1.stub_power(r4["2"], "GND", "D")
S1.items.append(f"(junction (at 40.64 139.7) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")
S1.items.append(f"(junction (at 40.64 111.76) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")
S1.items.append(f"(junction (at 53.34 111.76) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")
S1.items.append(f"(junction (at 40.64 154.94) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")
S1.items.append(f"(junction (at 22.86 182.88) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")

# ---- U1 RP2350-ETH ----------------------------------------------------------------
u1 = S1.place("RP", "U1", 152.4, 127.0, value="Waveshare RP2350-ETH")
L(u1["VSYS"], "VSYS", "L")
for pn, side in (("3", "L"), ("8", "L"), ("17", "R"), ("22", "R")):
    side_power(S1, u1[pn], "GND", side)
side_power(S1, u1["3V3(OUT)"], "+3V3", "L")
L(u1["GP26/ADC0"], "VBAT_SENSE", "L")
L(u1["GP27/ADC1"], "BUZZER", "L")
L(u1["GP22"], "BTN_START", "L")
for nm in ("VBUS", "3V3_EN", "ADC_VREF", "GP28/ADC2", "RUN"):
    S1.nc(u1[nm])
for gp, net in (("GP0", "LCD_DC"), ("GP1", "LCD_CS"), ("GP2", "LCD_SCK"), ("GP3", "LCD_MOSI"),
                ("GP4", "I2C_SDA"), ("GP5", "I2C_SCL"), ("GP6", "LCD_RST"), ("GP7", "LCD_BL"),
                ("GP8", "BTN_UP"), ("GP9", "BTN_NEXT")):
    L(u1[gp], net, "R")
S1.text("USB-C on U1: programming / serial log (115200).\nCH9120 Ethernet on GP17-GP21 (on-board, UDP client).\nGP28 spare.",
        134.62, 152.4)

# ---- U2 / U3 MCP23017 input expanders ----------------------------------------------
for ref, (mx, my), addr, bits, base in (("U2", (248.92, 63.5), "0x27", "A2 A1 A0 = 1 1 1 (all open)", 0),
                                        ("U3", (248.92, 165.1), "0x26", "A2 A1 A0 = 1 1 0 (A0 shorted)", 16)):
    u = S1.place("MCP", ref, mx, my, value=f"MCP23017_Board @{addr}")
    S1.stub_power(u["VCC"], "+3V3", "U")
    S1.stub_power(u["GND"], "GND", "D")
    L(u["SDA"], "I2C_SDA", "L")
    L(u["SCL"], "I2C_SCL", "L")
    S1.nc(u["INTA"]); S1.nc(u["INTB"])
    for i in range(8):
        S1.stub_label(u[f"PA{i}"], f"R{base + i + 1}_IN", "R", glob=True)
        S1.stub_label(u[f"PB{i}"], f"R{base + 9 + i}_IN", "R", glob=True)
    S1.text(f"I2C address {addr}\n{bits}\nAll pins inputs, pull-ups on.", mx - 10.16, my + 34.29)

# ---- LCD ----------------------------------------------------------------------------
lcd = S1.place("LCD", "DS1", 337.82, 63.5, value="Waveshare 1.9inch LCD")
side_power(S1, lcd["VCC"], "+3V3", "L")
side_power(S1, lcd["GND"], "GND", "L")
for pin, net in (("DIN", "LCD_MOSI"), ("CLK", "LCD_SCK"), ("CS", "LCD_CS"), ("DC", "LCD_DC"),
                 ("RST", "LCD_RST"), ("BL", "LCD_BL")):
    L(lcd[pin], net, "L")

# ---- buttons -----------------------------------------------------------------------
for i, (ref, net, val) in enumerate((("SW2", "BTN_UP", "UP"), ("SW3", "BTN_NEXT", "NEXT"),
                                     ("SW4", "BTN_START", "START"))):
    x = 322.58 + i * 20.32
    b = S1.place("SW", ref, x, 119.38, value=val)
    S1.wire(b["1"], (x, 111.76)); S1.label(net, (x, 111.76), 0)
    S1.stub_power(b["2"], "GND", "D")
S1.text("Buttons to GND, RP2350 internal pull-ups.", 314.96, 134.62)

# ---- sheet symbol for sheet 2 ---------------------------------------------------------
SX, SY, SW_, SH = 322.58, 172.72, 50.8, 15.24
S1.items.append(
    f'(sheet (at {n(SX)} {n(SY)}) (size {n(SW_)} {n(SH)}) (fields_autoplaced)\n'
    f'  (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000))\n  (uuid {SUB_SHEET})\n'
    f'  (property "Sheetname" "Test Connector" (at {n(SX)} {n(SY - 0.7)} 0) {eff("left bottom")})\n'
    f'  (property "Sheetfile" "test_connector.kicad_sch" (at {n(SX)} {n(SY + SH + 0.6)} 0) {eff("left top")})\n'
    f'  (instances (project {q(PROJECT)} (path "/{ROOT}" (page "2"))))\n)')
S1.text("J1 DRC16-70S + 1 k series packs.\nRn_IN global labels connect to U2/U3.", SX, SY + SH + 5.08)

S1.text("RELAYBOX TESTER - NOTES", 20.32, 210.82, size=1.778, bold=True)
S1.text("1. The tester's J1 (DRC16-70S) mates with the RelayBox J2 (DRC16-70P); the RJ45s are joined by an Ethernet cable.\n"
        "2. All 32 COM pins are tied to GND. Each NO pin goes through 1 k to an MCP23017 input with pull-up: a closed\n"
        "   relay reads LOW. Two MCP23017s = 32 inputs = 32 circuits (64 pins). Swapped COM wires are not detectable.\n"
        "3. U2 reads R1-R16 (GPA0-7 = R1-R8, GPB0-7 = R9-R16); U3 reads R17-R32. Same mapping as the RelayBox.\n"
        "4. The tester sends the RelayBox legacy UDP commands XX0/XX1/XX2 (XX = 00-1f) to the IP entered on the LCD.\n"
        "5. Use a protected 18650 cell. Do not connect J1 to live field wiring: tester inputs are 3.3 V logic.", 20.32, 215.9)

# =============================================================================
# Sheet 2 - test connector
# =============================================================================
S2 = Sheet(f"/{ROOT}/{SUB_SHEET}")
S2.sheet_tag = "2"
pin_net = {}
for r, (c, o) in gk.J2_MAP.items():
    pin_net[c] = ("COM", r); pin_net[o] = ("NO", r)
assert len(pin_net) == 64
unused = sorted(set(range(1, 71)) - set(pin_net))
j1 = S2.place("DRC70S", "J1", 76.2, 139.7, value="DRC16-70S")
BUS_X = {"L": 48.26, "R": 104.14}      # vertical GND bus each side, all COM pins join it
bus_pts = {"L": [], "R": []}
for pnum in range(1, 71):
    p = j1[str(pnum)]
    side = "L" if pnum <= 35 else "R"
    if pnum not in pin_net:
        S2.nc(p)
    elif pin_net[pnum][0] == "COM":
        e = (BUS_X[side], p[1])
        S2.wire(p, e)
        bus_pts[side].append(e)
    else:
        S2.stub_label(p, f"R{pin_net[pnum][1]}_NO", side)
for side, pts in bus_pts.items():
    pts.sort(key=lambda t: t[1])
    for a, b in zip(pts, pts[1:]):
        S2.wire(a, b)
    for pt in pts[:-1]:
        if pt is not pts[0]:
            S2.items.append(f"(junction (at {n(pt[0])} {n(pt[1])}) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")
    last = pts[-1]
    S2.wire(last, (last[0], last[1] + 5.08))
    S2.power("GND", last[0], last[1] + 5.08)
    S2.text("COM bus", last[0] - 2.54, pts[0][1] - 5.08)

for k in range(4):                       # RN1: R1-R8 ... RN4: R25-R32
    rx, ry = 190.5 + (k % 2) * 76.2, 76.2 + (k // 2) * 76.2
    rn = S2.place("RN", f"RN{k + 1}", rx, ry, value="8x 1k")
    for j in range(8):
        r = 8 * k + j + 1
        S2.stub_label(rn[str(j + 1)], f"R{r}_NO", "L")
        S2.stub_label(rn[str(16 - j)], f"R{r}_IN", "R", glob=True)

src = {r: (kk, ch) for kk, lst in gk.R_OUT.items() for ch, r in enumerate(lst, 1)}
table = "Relay  Box CH   COM  NO   Tester input\n" + "\n".join(
    f"R{r:<5} {src[r][0]} CH{src[r][1]:<3} {gk.J2_MAP[r][0]:<4} {gk.J2_MAP[r][1]:<4} "
    f"{'U2' if r <= 16 else 'U3'} {('GPA' if (r - 1) % 16 < 8 else 'GPB')}{(r - 1) % 8}" for r in range(1, 33))
S2.text("J1 PINOUT (same numbering as the RelayBox J2)", 149.86, 180.34, size=1.778, bold=True)
S2.text(table + f"\nUnused: {', '.join(map(str, unused))}", 149.86, 185.42)
S2.text("Series resistors protect the MCP23017 inputs from miswiring and ESD.\n"
        "Any DIP-16 isolated 8x1k network (e.g. 4116R-1-102) or 32 discrete 1k resistors.", 149.86, 168.91)


def write_sch(fname, file_uuid, sheet, title, c1, root):
    tail = '\n(sheet_instances (path "/" (page "1")))' if root else ""
    txt = (f'(kicad_sch (version 20230121) (generator eeschema)\n(uuid {file_uuid})\n(paper "A3")\n'
           f'{gk.title_block(title, c1, "RelayBox Tester Rev A")}\n{gk.lib_symbols(sheet.used)}\n' +
           "\n".join(sheet.items) + f"{tail}\n)\n")
    open(os.path.join(OUT, fname), "w").write(txt)


def main():
    write_sch(f"{PROJECT}.kicad_sch", ROOT, S1, "RelayBox Tester - Controller",
              "Sheet 1: RP2350-ETH, power, MCP23017 inputs, LCD, buttons, buzzer", True)
    write_sch("test_connector.kicad_sch", SUB_FILE, S2, "RelayBox Tester - Test Connector",
              "Sheet 2: J1 DRC16-70S and input protection", False)
    used = S1.used | S2.used
    open(os.path.join(OUT, "SuperPi.kicad_sym"), "w").write(
        '(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)\n' +
        "\n".join(SYMS[k].sexpr() for k in sorted(used)) + "\n)\n")
    open(os.path.join(OUT, "sym-lib-table"), "w").write(
        '(sym_lib_table\n  (version 7)\n  (lib (name "SuperPi")(type "KiCad")(uri "${KIPRJMOD}/SuperPi.kicad_sym")'
        '(options "")(descr "RelayBox Tester symbols"))\n)\n')
    pro = {"board": {}, "boards": [], "cvpcb": {"equivalence_files": []},
           "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
           "meta": {"filename": f"{PROJECT}.kicad_pro", "version": 1},
           "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
           "sheets": [[ROOT, "Root"], [SUB_SHEET, "Test Connector"]], "text_variables": {}}
    json.dump(pro, open(os.path.join(OUT, f"{PROJECT}.kicad_pro"), "w"), indent=2)
    print("wrote RelayBox Tester schematic")


if __name__ == "__main__":
    main()
