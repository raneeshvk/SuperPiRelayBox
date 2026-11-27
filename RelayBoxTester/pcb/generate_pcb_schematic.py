#!/usr/bin/env python3
"""Generate the RelayBox Tester PCB schematic (KiCad project in this folder).

Only the Waveshare RP2350-ETH is a plug-in module (2x 1x12 sockets, RJ45 at the board edge).
Everything else is built from components on the board:
  - 2x MCP23017 (SOIC-28W): inputs for the 32 relay NO lines, address straps 0x27 / 0x26
  - 8x 4x1k resistor arrays: input protection
  - IP5306 (eSOP-8): 18650 charger + 5 V boost, USB-C charge input, 2 status LEDs, KEY button
  - 18650 holder, slide power switch, SS14 into VSYS, battery voltage divider
  - active buzzer + NPN driver, 3 tall tactile buttons, 1x8 header for the Waveshare 1.9" LCD
  - J1: 2x35 plated holes, one per DRC16 pin: wires are soldered straight to the DRC16-70S cups.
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

# MCP23017 (SOIC-28W pinout)
SYMS["MCPIC"] = ic(
    "MCP23017", "U", "16-bit I2C I/O expander, SOIC-28W.",
    left=[(9, "VDD", "power_in"), (12, "SCL", "input"), (13, "SDA", "bidirectional"), None,
          (15, "A0", "input"), (16, "A1", "input"), (17, "A2", "input"), None, (18, "~{RESET}", "input"),
          (20, "INTA", "output"), (19, "INTB", "output"), (11, "NC", "no_connect"), (14, "NC", "no_connect"),
          None, None, None, (10, "VSS", "power_in")],
    right=[(21 + i, f"GPA{i}", "bidirectional") for i in range(8)] + [None] +
          [(1 + i, f"GPB{i}", "bidirectional") for i in range(8)],
    fp="Package_SO:SOIC-28W_7.5x17.9mm_P1.27mm", width=15.24)

# IP5306 (eSOP-8 + exposed pad 9 = GND)
SYMS["IP5306"] = ic(
    "IP5306", "U", "Injoinic IP5306 Li-ion charger + 5 V 2.4 A boost, eSOP-8.",
    left=[(1, "VIN", "passive"), None, (5, "KEY", "input"), None, (2, "LED1", "output"), (3, "LED2", "passive"),
          (4, "LED3", "output")],
    right=[(8, "VOUT", "power_out"), None, (7, "SW", "passive"), None, (6, "BAT", "passive"), None, None],
    bottom=[(9, "GND", "power_in", 0)],
    fp="Package_SO:SOIC-8-1EP_3.9x4.9mm_P1.27mm_EP2.29x3mm_ThermalVias", width=12.7)

# USB-C receptacle, power only (charging input)
SYMS["USBC"] = ic(
    "USB_C_Power", "J", "USB-C receptacle (16P), used for charging only: VBUS, GND, CC1/CC2 with 5.1k.",
    left=[], right=[("A4", "VBUS", "passive"), ("A9", "VBUS", "passive", True), ("B4", "VBUS", "passive", True),
                    ("B9", "VBUS", "passive", True), None, ("A5", "CC1", "passive"), ("B5", "CC2", "passive"), None,
                    ("A6", "D+", "passive"), ("B6", "D+", "passive", True), ("A7", "D-", "passive"),
                    ("B7", "D-", "passive", True), ("A8", "SBU1", "passive"), ("B8", "SBU2", "passive"), None,
                    ("A1", "GND", "passive"), ("A12", "GND", "passive", True), ("B1", "GND", "passive", True),
                    ("B12", "GND", "passive", True), ("SH", "SHIELD", "passive")],
    fp="Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", width=10.16)
# stacked duplicates must share the same position: move hidden VBUS/GND/D pins onto their visible pin
for grp in (("A4", "A9", "B4", "B9"), ("A1", "A12", "B1", "B12"), ("A6", "B6"), ("A7", "B7")):
    pins = {p["num"]: p for p in SYMS["USBC"].pins}
    for num in grp[1:]:
        pins[num]["y"] = pins[grp[0]]["y"]

# 4x resistor array: resistor k between pin k and pin 9-k
s = Sym("R_Pack04", "RN", "R_Pack04", "4 isolated resistors, convex 4x0603 (e.g. CAY16-102J4).",
        hide_pin_names=True, ref_at=(-2.54, 7.62), val_at=(-2.54, -7.62))
s.rect(-2.54, 5.08, 2.54, -5.08, fill="background")
for k in range(4):
    y = 3.81 - G * k
    s.gfx.append(rect_g(-1.524, y + 0.508, 1.524, y - 0.508, 0.2))
    s.pin(k + 1, "~", "passive", -5.08, y, 0)
    s.pin(8 - k, "~", "passive", 5.08, y, 180)
s.footprint = "Resistor_SMD:R_Array_Convex_4x0603"
SYMS["RN4"] = s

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

s = Sym("Conn_LCD_1x08", "J", "Conn_LCD_1x08", "1x8 header for the Waveshare 1.9inch LCD module cable.",
        ref_at=(-2.54, 12.7), val_at=(-2.54, -12.7))
s.rect(-2.54, 10.16, 10.16, -10.16)
for i, nm in enumerate(["VCC", "GND", "DIN", "CLK", "CS", "DC", "RST", "BL"]):
    s.pin(i + 1, nm, "passive", -5.08, 8.89 - G * i, 0)
s.footprint = "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical"
SYMS["LCDH"] = s

two_pin("R", "R", "R", "Resistor 0805.", [rect_g(-1.016, 2.54, 1.016, -2.54)], "Resistor_SMD:R_0805_2012Metric")
two_pin("C", "C", "C", "Ceramic capacitor 0805.",
        [poly([(-2.032, 0.508), (2.032, 0.508)], 0.4), poly([(-2.032, -0.508), (2.032, -0.508)], 0.4),
         poly([(0, 2.54), (0, 0.508)]), poly([(0, -2.54), (0, -0.508)])], "Capacitor_SMD:C_0805_2012Metric")
two_pin("L", "L", "L", "Power inductor 1 uH, Isat > 4.5 A, 7x7 mm.",
        ["(arc (start 0 2.54) (mid 0.635 1.905) (end 0 1.27) (stroke (width 0.254) (type default)) (fill (type none)))",
         "(arc (start 0 1.27) (mid 0.635 0.635) (end 0 0) (stroke (width 0.254) (type default)) (fill (type none)))",
         "(arc (start 0 0) (mid 0.635 -0.635) (end 0 -1.27) (stroke (width 0.254) (type default)) (fill (type none)))",
         "(arc (start 0 -1.27) (mid 0.635 -1.905) (end 0 -2.54) (stroke (width 0.254) (type default)) (fill (type none)))"],
        "Inductor_SMD:L_7.3x7.3_H4.5")
# LED / diodes: pin 1 = K (bottom), pin 2 = A (top) so current flows downwards
for key, name, desc, fp in (("LED", "LED", "LED 0805.", "LED_SMD:LED_0805_2012Metric"),
                            ("DS", "D_Schottky_V", "Schottky diode SMA (SS14).", "Diode_SMD:D_SMA"),
                            ("DSW", "D_Small_V", "Signal diode SOD-123 (1N4148W).", "Diode_SMD:D_SOD-123")):
    s = Sym(name, "D", name, desc, hide_pin_names=True, ref_at=(3.81, 1.27), val_at=(3.81, -1.27))
    s.gfx += [poly([(-1.27, 1.27), (1.27, 1.27), (0, -1.27), (-1.27, 1.27)], 0.254),
              poly([(-1.27, -1.27), (1.27, -1.27)], 0.254), poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, -1.27)])]
    if key == "LED":
        s.gfx += [poly([(1.778, 0.254), (2.794, -0.762)]), poly([(1.778, -0.508), (2.794, -1.524)])]
    s.pin("2", "A", "passive", 0, 5.08, 270)
    s.pin("1", "K", "passive", 0, -5.08, 90)
    s.footprint = fp
    SYMS[key] = s
two_pin("SW", "SW_Push", "SW", "Tactile switch 6x6 mm.",
        [poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, -1.27)]), poly([(-1.016, 1.27), (-1.016, -1.27)]),
         poly([(-1.524, 0), (-2.54, 0)]), poly([(-2.54, 1.016), (-2.54, -1.016)])],
        "Button_Switch_THT:SW_PUSH_6mm_H13mm")
two_pin("BZ", "Buzzer_Active", "BZ", "Active buzzer 5 V, 12 mm, 7.6 mm pin spacing.",
        [rect_g(-2.54, 2.54, 2.032, -2.54), poly([(2.032, 1.524), (3.302, 2.54), (3.302, -2.54), (2.032, -1.524)])],
        "Buzzer_Beeper:Buzzer_12x9.5RM7.6", names=("+", "-"))
two_pin("BT", "Battery_18650", "BT", "18650 holder (Keystone 1042). Use a protected cell.",
        [poly([(-2.54, 1.27), (2.54, 1.27)], 0.5), poly([(-1.27, 0.254), (1.27, 0.254)], 0.5),
         poly([(0, 2.54), (0, 1.27)]), poly([(0, -2.54), (0, 0.254)])],
        "Battery:BatteryHolder_Keystone_1042_1x18650", names=("+", "-"))
s = Sym("SW_SPDT", "SW", "SW_SPDT", "Slide switch SPDT (C&K PCM12).", ref_at=(3.81, 3.81), val_at=(3.81, -3.81))
s.gfx += [poly([(-2.54, 0), (1.778, 1.524)]), "(circle (center -2.54 0) (radius 0.508) (stroke (width 0) (type default)) (fill (type none)))"]
s.pin("2", "C", "passive", -5.08, 0, 0, length=2.54)
s.pin("1", "A", "passive", 5.08, 2.54, 180, length=2.54)
s.pin("3", "B", "passive", 5.08, -2.54, 180, length=2.54)
s.footprint = "Button_Switch_SMD:SW_SPDT_PCM12"
SYMS["SPDT"] = s
s = Sym("Q_NPN_BEC", "Q", "MMBT3904", "NPN transistor SOT-23 (1 = B, 2 = E, 3 = C).",
        ref_at=(5.08, 1.27), val_at=(5.08, -1.27))
s.gfx += [poly([(0.635, 1.905), (0.635, -1.905)], 0.4), poly([(0.635, 0.635), (2.54, 2.54)]),
          poly([(0.635, -0.635), (2.54, -2.54)]),
          poly([(1.778, -2.286), (2.54, -2.54), (2.286, -1.778), (1.778, -2.286)], fill="outline"),
          "(circle (center 1.27 0) (radius 2.8194) (stroke (width 0.254) (type default)) (fill (type none)))"]
s.pin("1", "B", "passive", -5.08, 0, 0, length=5.715)
s.pin("2", "E", "passive", 2.54, -5.08, 90, length=2.54)
s.pin("3", "C", "passive", 2.54, 5.08, 270, length=2.54)
s.footprint = "Package_TO_SOT_SMD:SOT-23"
SYMS["Q"] = s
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


def snubber(sh, rref, cref, x, y, net):
    """2 ohm + 10 uF in series to GND (IP5306 datasheet)."""
    r = sh.place("R", rref, x, y, value="2R")
    c = sh.place("C", cref, x, y + 12.7, value="10uF")
    sh.wire(r["1"], (x, y - 7.62)); sh.label(net, (x, y - 7.62), 0)
    sh.wire(r["2"], c["1"])
    sh.stub_power(c["2"], "GND", "D")


# ---- USB-C charge input ----------------------------------------------------------
usb = S1.place("USBC", "J3", 30.48, 63.5, value="USB-C (charge)")
L(usb["A4"], "VBUS", "R")
for p, rref in (("A5", "R13"), ("B5", "R14")):
    pt = usb[p]
    r = S1.place("R", rref, pt[0] + 12.7, pt[1] + 5.08, value="5.1k")
    S1.wire(pt, (pt[0] + 12.7, pt[1])); S1.wire((pt[0] + 12.7, pt[1]), r["1"])
    S1.stub_power(r["2"], "GND", "D")
for p in ("A6", "A7", "A8", "B8"):
    S1.nc(usb[p])
side_power(S1, usb["A1"], "GND", "R")
S1.wire(usb["SH"], (usb["SH"][0] + G, usb["SH"][1])); S1.wire((usb["SH"][0] + G, usb["SH"][1]), (usb["A1"][0] + G, usb["A1"][1]))

# ---- IP5306 charger / boost ---------------------------------------------------------
ipx, ipy = 101.6, 60.96
ip = S1.place("IP5306", "U4", ipx, ipy)
L(ip["VIN"], "VBUS", "L")
L(ip["KEY"], "IP_KEY", "L")
L(ip["LED1"], "IP_LED1", "L")
L(ip["LED2"], "VBAT", "L")       # 2-LED mode: LED2 tied to BAT
L(ip["LED3"], "IP_LED3", "L")
L(ip["VOUT"], "VOUT", "R")
L(ip["SW"], "IP_SW", "R")
L(ip["BAT"], "VBAT", "R")
S1.stub_power(ip["GND"], "GND", "D")
l1 = S1.place("L", "L1", 132.08, 48.26, value="1uH Isat>4.5A")
S1.wire(l1["1"], (132.08, 40.64)); S1.label("IP_SW", (132.08, 40.64), 0)
S1.wire(l1["2"], (132.08, 55.88)); S1.label("VBAT", (132.08, 55.88), 0)
cap_to_gnd(S1, "C10", 50.8, 96.52, "VBUS", "10uF")
snubber(S1, "R10", "C11", 63.5, 96.52, "VBUS")
cap_to_gnd(S1, "C12", 81.28, 96.52, "VBAT", "10uF")
snubber(S1, "R12", "C13", 93.98, 96.52, "VBAT")
for i, ref in enumerate(("C14", "C15", "C16")):
    cap_to_gnd(S1, ref, 111.76 + i * 10.16, 96.52, "VOUT", "22uF")
# status LEDs (2-LED mode: LED1 = charging/full, LED3 = discharging/low battery)
for ref, net, val, x in (("D3", "IP_LED1", "CHG red", 147.32), ("D4", "IP_LED3", "BAT green", 157.48)):
    d = S1.place("LED", ref, x, 96.52, value=val)
    S1.wire(d["2"], (x, 88.9)); S1.label(net, (x, 88.9), 0)
    S1.stub_power(d["1"], "GND", "D")
# KEY: 10k + button to GND (short press wakes the boost)
r11 = S1.place("R", "R11", 170.18, 91.44, value="10k")
sw5 = S1.place("SW", "SW5", 170.18, 109.22, value="PWR KEY")
S1.wire(r11["1"], (170.18, 83.82)); S1.label("IP_KEY", (170.18, 83.82), 0)
S1.wire(r11["2"], sw5["1"])
S1.stub_power(sw5["2"], "GND", "D")
# battery
bt = S1.place("BT", "BT1", 182.88, 96.52, value="18650 (protected)")
S1.wire(bt["+"], (182.88, 88.9)); S1.label("VBAT", (182.88, 88.9), 0)
S1.wire(bt["-"], (182.88, 104.14)); S1.power("GND", 182.88, 104.14)
S1.wire((182.88, 104.14), (190.5, 104.14)); S1.power("PWR_FLAG", 190.5, 104.14)

# ---- power switch, VSYS diode, battery sense ------------------------------------------
sw1 = S1.place("SPDT", "SW1", 50.8, 132.08, value="POWER")
L(sw1["C"], "VOUT", "L")
S1.wire(sw1["A"], (63.5, sw1["A"][1])); S1.power("+5V", 63.5, sw1["A"][1])
S1.wire((63.5, sw1["A"][1]), (71.12, sw1["A"][1])); S1.power("PWR_FLAG", 71.12, sw1["A"][1])
S1.nc(sw1["B"])
d1 = S1.place("DS", "D1", 83.82, 137.16, value="SS14")
S1.wire(d1["2"], (83.82, 129.54)); S1.power("+5V", 83.82, 129.54)
S1.wire(d1["1"], (83.82, 147.32)); S1.label("VSYS", (83.82, 147.32), 0)
r1 = S1.place("R", "R1", 101.6, 132.08, value="100k")
r2 = S1.place("R", "R2", 101.6, 147.32, value="100k")
c1 = S1.place("C", "C1", 114.3, 147.32, value="100n")
S1.wire(r1["1"], (101.6, 124.46)); S1.label("VBAT", (101.6, 124.46), 0)
S1.wire(r1["2"], (101.6, 139.7)); S1.wire((101.6, 139.7), r2["1"])
S1.wire((101.6, 139.7), (114.3, 139.7)); S1.wire((114.3, 139.7), c1["1"])
S1.wire((114.3, 139.7), (124.46, 139.7)); S1.label("VBAT_SENSE", (124.46, 139.7), 0)
S1.stub_power(r2["2"], "GND", "D"); S1.stub_power(c1["2"], "GND", "D")
for xy in ((101.6, 139.7), (114.3, 139.7)):
    S1.items.append(f"(junction (at {n(xy[0])} {n(xy[1])}) (diameter 0) (color 0 0 0 0) (uuid {gk.U()}))")

# ---- buzzer --------------------------------------------------------------------------
bz = S1.place("BZ", "BZ1", 152.4, 134.62, value="Buzzer 5V active")
d2 = S1.place("DSW", "D2", 142.24, 134.62, value="1N4148W")
q1 = S1.place("Q", "Q1", 149.86, 152.4)
r3 = S1.place("R", "R3", 134.62, 162.56, value="1k")
r4 = S1.place("R", "R4", 134.62, 177.8, value="10k")
S1.wire(bz["+"], (152.4, 127.0)); S1.power("+5V", 152.4, 127.0)
S1.wire(d2["1"], (142.24, 127.0)); S1.wire((142.24, 127.0), (152.4, 127.0))       # D2 K -> +5V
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
L(u1["GP22"], "BTN_START", "L")
for nm in ("VBUS", "3V3_EN", "ADC_VREF", "GP28/ADC2", "RUN"):
    S1.nc(u1[nm])
for gp, net in (("GP0", "LCD_DC"), ("GP1", "LCD_CS"), ("GP2", "LCD_SCK"), ("GP3", "LCD_MOSI"),
                ("GP6", "LCD_RST"), ("GP7", "LCD_BL"), ("GP8", "BTN_UP"), ("GP9", "BTN_NEXT")):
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
S1.text("Sheet 2: J1 DRC16 wire pads, 1k arrays,\n2x MCP23017 (0x27, 0x26), I2C pull-ups.", SX, SY + SH + 5.08)

S1.text("RELAYBOX TESTER PCB - NOTES", 20.32, 200.66, size=1.778, bold=True)
S1.text("1. IP5306 circuit per the Injoinic datasheet (2-LED mode): L1 1 uH (Isat > 4.5 A, DCR < 10 mOhm), 10 uF on VIN and BAT\n"
        "   with 2R + 10 uF snubbers, 3x 22 uF on VOUT, all ceramic >= 16 V. Charge current up to 2.1 A: keep VBUS/SW/VBAT/VOUT/GND wide.\n"
        "2. D3 CHG: blinks while charging, on when full. D4 BAT: on while running, blinks when the battery is low.\n"
        "   SW5 (PWR KEY) wakes the boost if it went to standby; the tester load (> 45 mA) keeps it running.\n"
        "3. SW1 switches the 5 V output. D1 lets USB on the RP2350-ETH and the battery both feed VSYS.\n"
        "4. Netlist and GPIO use match ../hardware and firmware/src/pins.h.", 20.32, 205.74)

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

for k in range(8):                       # RN1: R1-R4 ... RN8: R29-R32
    rx, ry = 134.62 + (k % 2) * 33.02, 50.8 + (k // 2) * 22.86
    rn = S2.place("RN4", f"RN{k + 1}", rx, ry, value="4x 1k")
    for j in range(4):
        r = 4 * k + j + 1
        S2.stub_label(rn[str(j + 1)], f"R{r}_NO", "L")
        S2.stub_label(rn[str(8 - j)], f"R{r}_IN", "R")

for ref, (mx, my), addr, straps, base in (("U2", (238.76, 66.04), "0x27", ("+3V3", "+3V3", "+3V3"), 0),
                                          ("U3", (238.76, 152.4), "0x26", ("GND", "+3V3", "+3V3"), 16)):
    u = S2.place("MCPIC", ref, mx, my, value=f"MCP23017 @{addr}")
    side_power(S2, u["VDD"], "+3V3", "L")
    side_power(S2, u["VSS"], "GND", "L")
    S2.stub_label(u["SCL"], "I2C_SCL", "L", glob=True)
    S2.stub_label(u["SDA"], "I2C_SDA", "L", glob=True)
    for a, net in zip(("A0", "A1", "A2"), straps):
        side_power(S2, u[a], net, "L")
    S2.stub_label(u["~{RESET}"], f"{ref}_RST", "L")
    for p in ("INTA", "INTB", "11", "14"):
        S2.nc(u[p])
    for i in range(8):
        S2.stub_label(u[f"GPA{i}"], f"R{base + i + 1}_IN", "R")
        S2.stub_label(u[f"GPB{i}"], f"R{base + 9 + i}_IN", "R")
    # decoupling + reset pull-up
    c = S2.place("C", "C2" if ref == "U2" else "C3", mx - 30.48, my - 15.24, value="100n")
    S2.wire(c["1"], (mx - 30.48, my - 22.86)); S2.power("+3V3", mx - 30.48, my - 22.86)
    S2.stub_power(c["2"], "GND", "D")
    r = S2.place("R", "R7" if ref == "U2" else "R8", mx - 40.64, my - 15.24, value="10k")
    S2.wire(r["1"], (mx - 40.64, my - 22.86)); S2.power("+3V3", mx - 40.64, my - 22.86)
    S2.wire(r["2"], (mx - 40.64, my - 7.62)); S2.label(f"{ref}_RST", (mx - 40.64, my - 7.62), 0)
    S2.text(f"I2C address {addr} (A2 A1 A0 = {'1 1 1' if ref == 'U2' else '1 1 0'})", mx - 7.62, my + 30.48)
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

    # DRC16 wire pads. The holes are for hand-soldered wires, so their physical order is free: they are
    # grouped by relay in the same left-to-right order as the resistor arrays / MCP23017 inputs
    # (R9-R16 | R1-R8 | R25-R32 | R17-R24), each relay's NO hole above its COM hole, groups 25.4 mm apart.
    # The DRC16 pin number is printed beside every hole; the 6 unused pins sit at the right end.
    L_ = fp_header("DRC16_WirePads_2x35", "70 plated holes for wires to a DRC16-70S, pad n = DRC16 pin n, grouped by relay")
    groups = [list(range(9, 17)), list(range(1, 9)), list(range(25, 33)), list(range(17, 25))]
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
        L_.append(fp_text(f"R{rel[0]}-R{rel[-1]}  NO", g * 25.4 + 8.89, ROW_NO - 4.6, size=0.9))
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
           f'{gk.title_block(title, c1, "RelayBox Tester PCB Rev A")}\n{gk.lib_symbols(sheet.used)}\n' +
           "\n".join(sheet.items) + f"{tail}\n)\n")
    open(os.path.join(OUT, fname), "w").write(txt)


def main():
    write_sch(f"{PROJECT}.kicad_sch", ROOT, S1, "RelayBox Tester PCB - Power, Controller, UI",
              "Sheet 1: IP5306 charger/boost, RP2350-ETH, buzzer, buttons, LCD header", True)
    write_sch("inputs.kicad_sch", SUB_FILE, S2, "RelayBox Tester PCB - Inputs",
              "Sheet 2: DRC16 wire pads, 1k arrays, 2x MCP23017", False)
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
    power_nets = ["/VBUS", "/VBAT", "/IP_SW", "/VOUT", "+5V"]
    net_settings = {
        # Power 0.6 mm: the widest track that can enter the IP5306 (eSOP-8) and USB-C pads without necking down.
        # The charge loop is only a few mm long and sits on solid GND copper on both layers.
        "classes": [nc("Default", 0.25), nc("Power", 0.6, 0.2, 0.8, 0.4), nc("Supply", 0.4, 0.2, 0.7, 0.35)],
        "meta": {"version": 3},
        "netclass_patterns": [{"netclass": "Power", "pattern": p_} for p_ in power_nets] +
                             [{"netclass": "Supply", "pattern": p_} for p_ in ("+3V3", "/VSYS", "GND")],
    }
    pro = {"board": {"design_settings": {"rules": {"min_clearance": 0.2, "min_track_width": 0.2,
                                                   "min_via_diameter": 0.45, "min_through_hole_diameter": 0.2,
                                                   "min_copper_edge_clearance": 0.4}}},
           "net_settings": net_settings, "boards": [], "cvpcb": {"equivalence_files": []},
           "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
           "meta": {"filename": f"{PROJECT}.kicad_pro", "version": 1},
           "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
           "sheets": [[ROOT, "Root"], [SUB_SHEET, "Inputs"]], "text_variables": {}}
    json.dump(pro, open(os.path.join(OUT, f"{PROJECT}.kicad_pro"), "w"), indent=2)
    print("wrote RelayBox Tester PCB schematic + footprints")


if __name__ == "__main__":
    main()
