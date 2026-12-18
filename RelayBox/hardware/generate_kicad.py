#!/usr/bin/env python3
"""Generate the SuperPi Relay Box KiCad project (schematic + symbol library).

Writes, next to this script:
  SuperPiRelayBox.kicad_pro      project
  SuperPiRelayBox.kicad_sch      sheet 1 (root): controller, expanders, relay modules
  relay_outputs.kicad_sch        sheet 2: J2 DRC16 70P relay-output connector
  SuperPi.kicad_sym              project symbol library
  sym-lib-table                  registers SuperPi.kicad_sym for this project

Run:  python3 generate_kicad.py
"""
import json
import os
import uuid

OUT = os.path.dirname(os.path.abspath(__file__))
PROJECT = "SuperPiRelayBox"
LIB = "SuperPi"
REV = "N"
DATE = "2026-11-26"
G = 2.54  # grid

# deterministic UUIDs so re-running the script gives a stable diff
_NS = uuid.UUID("6b1f3c1e-4a51-4c1e-9d55-5e7a0c0ffee0")
_cnt = [0]


def U():
    _cnt[0] += 1
    return str(uuid.uuid5(_NS, str(_cnt[0])))


def q(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def n(v):
    v = round(v, 4)
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


FONT = "(font (size 1.27 1.27))"


def eff(justify=None, hide=False, size=1.27, bold=False):
    f = f"(font (size {n(size)} {n(size)}){' bold' if bold else ''})"
    j = f" (justify {justify})" if justify else ""
    h = " hide" if hide else ""
    return f"(effects {f}{j}{h})"


# =============================================================================
# Design data
# =============================================================================
# relay number for each (board, channel)
R_OUT = {"K1": list(range(8, 0, -1)), "K2": list(range(9, 17)),
         "K3": list(range(24, 16, -1)), "K4": list(range(25, 33))}
# relay -> (COM pin, NO pin) on J2
J2_MAP = {1: (50, 64), 2: (65, 66), 3: (51, 52), 4: (37, 38), 5: (67, 68), 6: (53, 54),
          7: (69, 70), 8: (55, 56), 9: (13, 14), 10: (27, 28), 11: (41, 42), 12: (11, 12),
          13: (25, 26), 14: (39, 40), 15: (9, 10), 16: (23, 24), 17: (57, 58), 18: (43, 44),
          19: (29, 30), 20: (59, 60), 21: (45, 46), 22: (61, 62), 23: (47, 48), 24: (49, 63),
          25: (5, 6), 26: (19, 20), 27: (33, 34), 28: (3, 4), 29: (17, 18), 30: (31, 32),
          31: (1, 2), 32: (15, 16)}
# expander port bit -> relay number:  U2 GPA0-7 = R1-8, GPB0-7 = R9-16; U3 = R17-32
EXP = {"U2": 0, "U3": 16}

# footprints (KiCad standard libraries). "exact" = matches the real part's pads;
# "placeholder" = pad count matches the symbol, physical part has no library footprint.
FOOTPRINTS = {
    "Pico":   ("Module:RaspberryPi_Pico_Common_THT", "exact (Pico 40-pin pinout; W5100S-EVB-Pico board outline is longer)"),
    "Jack":   ("Connector_BarrelJack:BarrelJack_Horizontal", "exact (1 = centre +, 2 = sleeve -, 3 = switch unused)"),
    "MCP":    ("Connector_PinHeader_2.54mm:PinHeader_1x22_P2.54mm_Vertical", "placeholder (Waveshare MCP23017 board)"),
    "Relay":  ("Connector_PinHeader_2.54mm:PinHeader_1x35_P2.54mm_Vertical", "placeholder (8-ch relay module)"),
    "DRC16":  ("Connector_PinHeader_2.54mm:PinHeader_2x35_P2.54mm_Vertical", "placeholder (DRC16 70P connector)"),
}

# =============================================================================
# Symbol library
# =============================================================================


class Sym:
    def __init__(self, name, ref, value, desc, power=False, hide_pin_names=False,
                 hide_pin_numbers=False, ref_at=(0, 0), val_at=(0, 0)):
        self.name, self.ref, self.value, self.desc = name, ref, value, desc
        self.power, self.hide_pin_names, self.hide_pin_numbers = power, hide_pin_names, hide_pin_numbers
        self.ref_at, self.val_at = ref_at, val_at
        self.footprint = ""
        self.in_bom = True
        self.pins = []       # dicts: num, name, type, x, y, ang, len, hide
        self.gfx = []        # s-expr strings

    def pin(self, num, name, typ, x, y, ang, length=G, hide=False):
        self.pins.append(dict(num=str(num), name=name, type=typ, x=x, y=y, ang=ang, len=length, hide=hide))

    def rect(self, x0, y0, x1, y1, fill="background"):
        self.gfx.append(f"(rectangle (start {n(x0)} {n(y0)}) (end {n(x1)} {n(y1)}) "
                        f"(stroke (width 0.254) (type default)) (fill (type {fill})))")

    def poly(self, pts, width=0, dash=False, fill="none"):
        p = " ".join(f"(xy {n(x)} {n(y)})" for x, y in pts)
        self.gfx.append(f"(polyline (pts {p}) (stroke (width {n(width)}) (type {'dash' if dash else 'default'})) "
                        f"(fill (type {fill})))")

    def text(self, s, x, y, ang=0, size=1.27):
        self.gfx.append(f"(text {q(s)} (at {n(x)} {n(y)} {n(ang * 10)}) {eff(size=size)})")

    def sexpr(self, prefix=""):
        hdr = f"(symbol {q(prefix + self.name)}"
        if self.power:
            hdr += " (power)"
        if self.hide_pin_numbers:
            hdr += " (pin_numbers hide)"
        hdr += f" (pin_names (offset {'0' if self.power else '1.016'}){' hide' if self.hide_pin_names else ''})"
        hdr += f" (in_bom {'yes' if self.in_bom else 'no'}) (on_board yes)"
        out = [hdr,
               f'  (property "Reference" {q(self.ref)} (at {n(self.ref_at[0])} {n(self.ref_at[1])} 0) {eff(hide=self.power)})',
               f'  (property "Value" {q(self.value)} (at {n(self.val_at[0])} {n(self.val_at[1])} 0) {eff()})',
               f'  (property "Footprint" {q(self.footprint)} (at 0 0 0) {eff(hide=True)})',
               f'  (property "Datasheet" "" (at 0 0 0) {eff(hide=True)})',
               f'  (property "ki_description" {q(self.desc)} (at 0 0 0) {eff(hide=True)})',
               f"  (symbol {q(self.name + '_0_1')}"]
        out += ["    " + g for g in self.gfx]
        out.append("  )")
        out.append(f"  (symbol {q(self.name + '_1_1')}")
        for p in self.pins:
            out.append(f"    (pin {p['type']} line (at {n(p['x'])} {n(p['y'])} {p['ang']}) (length {n(p['len'])})"
                       f"{' hide' if p['hide'] else ''} (name {q(p['name'])} {eff()}) (number {q(p['num'])} {eff()}))")
        out.append("  )")
        out.append(")")
        return "\n".join(out)


SYMS = {}

# ---- W5100S-EVB-Pico --------------------------------------------------------
s = Sym("W5100S-EVB-Pico", "U", "W5100S-EVB-Pico",
        "WIZnet W5100S-EVB-Pico: RP2040 + W5100S Ethernet, Pico pinout. GP16-GP21 used on-board by the W5100S.",
        ref_at=(-15.24, 27.94), val_at=(5.08, -27.94))
s.rect(-15.24, 25.4, 15.24, -25.4)
left = ["GP0", "GP1", "GP2", "GP3", "GP4", "GP5", "GP6", "GP7", "GP8", "GP9", "GP10", "GP11", "GP12",
        "GP13", "GP14", "GP15"]
left_num = [1, 2, 4, 5, 6, 7, 9, 10, 11, 12, 14, 15, 16, 17, 19, 20]
for i, (nm, num) in enumerate(zip(left, left_num)):
    s.pin(num, nm, "bidirectional", -17.78, 22.86 - G * i, 0)
right = [(40, "VBUS", "passive", 22.86), (39, "VSYS", "passive", 20.32), (36, "3V3(OUT)", "power_out", 17.78),
         (37, "3V3_EN", "input", 15.24), (30, "RUN", "input", 12.7), (35, "ADC_VREF", "passive", 10.16),
         (21, "GP16/W5100S_MISO", "bidirectional", 5.08), (22, "GP17/W5100S_CS", "bidirectional", 2.54),
         (24, "GP18/W5100S_SCK", "bidirectional", 0), (25, "GP19/W5100S_MOSI", "bidirectional", -2.54),
         (26, "GP20/W5100S_RST", "bidirectional", -5.08), (27, "GP21/W5100S_INT", "bidirectional", -7.62),
         (29, "GP22", "bidirectional", -12.7), (31, "GP26/ADC0", "bidirectional", -15.24),
         (32, "GP27/ADC1", "bidirectional", -17.78), (34, "GP28/ADC2", "bidirectional", -20.32)]
for num, nm, typ, y in right:
    s.pin(num, nm, typ, 17.78, y, 180)
for k, num in enumerate([38, 3, 8, 13, 18, 23, 28]):      # stacked GND pins
    s.pin(num, "GND", "power_in" if k == 0 else "passive", -7.62, -27.94, 90, hide=k > 0)
s.pin(33, "AGND", "passive", -2.54, -27.94, 90)
SYMS["Pico"] = s

# ---- Waveshare MCP23017 board -----------------------------------------------
s = Sym("MCP23017_Board", "U", "MCP23017_Board",
        "Waveshare MCP23017 IO Expansion Board. Address pads A0-A2: open = 1, shorted = 0 (0x20 + A2A1A0).",
        ref_at=(-10.16, 25.4), val_at=(-2.54, -25.4))
s.rect(-10.16, 22.86, 10.16, -22.86)
s.pin(1, "VCC", "power_in", -5.08, 25.4, 270)
s.pin(2, "GND", "power_in", -5.08, -25.4, 90)
s.pin(3, "SDA", "bidirectional", -12.7, 10.16, 0)
s.pin(4, "SCL", "input", -12.7, 7.62, 0)
s.pin(5, "INTA", "output", -12.7, -5.08, 0)
s.pin(6, "INTB", "output", -12.7, -7.62, 0)
for i in range(8):
    s.pin(7 + i, f"PA{i}", "bidirectional", 12.7, 20.32 - G * i, 180)
    s.pin(15 + i, f"PB{i}", "bidirectional", 12.7, -2.54 - G * i, 180)
SYMS["MCP"] = s

# ---- 8-channel relay module -------------------------------------------------
s = Sym("Relay_Module_8CH", "K", "Relay_Module_8CH",
        "8-channel 5 V opto-isolated relay module, active-low inputs, SPDT contacts 10 A 250 VAC / 30 VDC.",
        ref_at=(-12.7, 35.56), val_at=(-2.54, -35.56))
s.rect(-12.7, 33.02, 12.7, -33.02)
s.poly([(1.27, 31.75), (1.27, -31.75)], dash=True)
s.pin(1, "VCC", "power_in", -7.62, 35.56, 270)
s.pin(2, "GND", "power_in", -7.62, -35.56, 90)
s.pin(11, "JD-VCC", "power_in", -2.54, 35.56, 270)
rows = [27.94 - G * k for k in range(24)]
for ch in range(8):
    s.pin(3 + ch, f"IN{ch + 1}", "input", -15.24, rows[3 * ch + 1], 0)
    for j, t in enumerate(("NC", "COM", "NO")):
        s.pin(12 + 3 * ch + j, f"CH{ch + 1}_{t}", "passive", 15.24, rows[3 * ch + j], 180)
SYMS["Relay"] = s

# ---- DRC16 70P connector ----------------------------------------------------
s = Sym("DRC16_70P", "J", "DRC16_70P", "DRC16 70-pin connector (relay outputs).",
        hide_pin_names=True, ref_at=(-5.08, 48.26), val_at=(-5.08, -48.26))
s.rect(-5.08, 45.72, 5.08, -45.72)
for i in range(35):
    s.pin(i + 1, "~", "passive", -7.62, 43.18 - G * i, 0)
    s.pin(i + 36, "~", "passive", 7.62, 43.18 - G * i, 180)
SYMS["DRC16"] = s

# ---- DC barrel jack ---------------------------------------------------------
s = Sym("Barrel_Jack", "J", "Barrel_Jack", "DC barrel jack 5.5 x 2.1 mm, centre positive.",
        ref_at=(-5.08, 6.35), val_at=(-5.08, -6.35))
s.rect(-5.08, 3.81, 2.54, -3.81)
s.pin(1, "+", "passive", 5.08, 2.54, 180)
s.pin(2, "-", "passive", 5.08, -2.54, 180)
SYMS["Jack"] = s

# ---- Schottky diode ---------------------------------------------------------
s = Sym("D_Schottky", "D", "D_Schottky", "Schottky diode.", hide_pin_names=True,
        ref_at=(0, 2.54), val_at=(0, -2.54))
s.poly([(1.27, 1.27), (1.27, -1.27), (-1.27, 0), (1.27, 1.27)], width=0.254, fill="none")
s.poly([(-1.905, 1.27), (-1.905, 1.016)], width=0.254)
s.poly([(-1.905, 1.27), (-1.27, 1.27), (-1.27, -1.27), (-0.635, -1.27), (-0.635, -1.016)], width=0.254)
s.pin(1, "K", "passive", -3.81, 0, 0, length=2.54)
s.pin(2, "A", "passive", 3.81, 0, 180, length=2.54)
SYMS["D"] = s


# ---- power symbols ----------------------------------------------------------
def power_up(name):
    s = Sym(name, "#PWR", name, f"Power symbol: global net {name}.", power=True,
            hide_pin_numbers=True, ref_at=(0, -3.81), val_at=(0, 3.556))
    s.poly([(-0.762, 1.27), (0, 2.54)]); s.poly([(0, 0), (0, 2.54)]); s.poly([(0, 2.54), (0.762, 1.27)])
    s.pin(1, name, "power_in", 0, 0, 90, length=0, hide=True)
    return s


SYMS["+5V"] = power_up("+5V")
SYMS["+3V3"] = power_up("+3V3")
s = Sym("GND", "#PWR", "GND", "Power symbol: ground.", power=True, hide_pin_numbers=True,
        ref_at=(0, -6.35), val_at=(0, -3.81))
s.poly([(0, 0), (0, -1.27), (1.27, -1.27), (0, -2.54), (-1.27, -1.27), (0, -1.27)])
s.pin(1, "GND", "power_in", 0, 0, 270, length=0, hide=True)
SYMS["GND"] = s
s = Sym("PWR_FLAG", "#FLG", "PWR_FLAG", "Marks a net as driven by a power source (ERC).", power=True,
        hide_pin_numbers=True, ref_at=(0, 1.905), val_at=(0, 3.81))
s.poly([(0, 0), (0, 1.27), (-1.016, 1.905), (0, 2.54), (1.016, 1.905), (0, 1.27)])
s.pin(1, "pwr", "power_out", 0, 0, 90, length=0, hide=True)
SYMS["PWR_FLAG"] = s

for _k, (_fp, _why) in FOOTPRINTS.items():
    SYMS[_k].footprint = _fp

# =============================================================================
# Schematic builder
# =============================================================================
ROOT_UUID = U()
SUB_SHEET_UUID = U()     # uuid of the sheet symbol on the root page
SUB_FILE_UUID = U()


class Sheet:
    def __init__(self, path):
        self.path = path      # instance path
        self.items = []
        self.used = set()
        self.pwr_n = 0

    def place(self, key, ref, x, y, value=None, ref_off=None, val_off=None, hide_ref=False, rot=0):
        """rot is only for symbols whose pins sit at their origin (power symbols)."""
        sym = SYMS[key]
        self.used.add(key)
        value = value if value is not None else sym.value
        ro = ref_off or (sym.ref_at[0], -sym.ref_at[1])
        vo = val_off or (sym.val_at[0], -sym.val_at[1])
        rj = "" if sym.power else "left"
        pins = "\n".join(f'  (pin {q(p["num"])} (uuid {U()}))' for p in sym.pins)
        self.items.append(
            f'(symbol (lib_id {q(LIB + ":" + sym.name)}) (at {n(x)} {n(y)} {rot}) (unit 1)\n'
            f'  (in_bom {"yes" if sym.in_bom else "no"}) (on_board yes) (dnp no)\n  (uuid {U()})\n'
            f'  (property "Reference" {q(ref)} (at {n(x + ro[0])} {n(y + ro[1])} {rot}) {eff(rj or None, hide=hide_ref or sym.power)})\n'
            f'  (property "Value" {q(value)} (at {n(x + vo[0])} {n(y + vo[1])} {rot}) {eff(rj or None)})\n'
            f'  (property "Footprint" {q(sym.footprint)} (at {n(x)} {n(y)} 0) {eff(hide=True)})\n'
            f'  (property "Datasheet" "" (at {n(x)} {n(y)} 0) {eff(hide=True)})\n'
            f'{pins}\n'
            f'  (instances (project {q(PROJECT)} (path {q(self.path)} (reference {q(ref)}) (unit 1))))\n)')
        # pin connection points in sheet coordinates (lib Y is up, sheet Y is down)
        return {p["num"]: (x + p["x"], y - p["y"]) for p in sym.pins} | \
               {p["name"]: (x + p["x"], y - p["y"]) for p in sym.pins if p["name"] != "~"}

    def power(self, key, x, y, rot=0):
        """rot: 0 = default, 90 = turned to point left (GND points right), 270 = the opposite."""
        self.pwr_n += 1
        prefix = "#FLG" if key == "PWR_FLAG" else "#PWR"
        vo = None
        if rot in (90, 270):
            left = (rot == 90) != (key == "GND")
            vo = (-6.35, 0) if left else (3.81, 0)
        self.place(key, f"{prefix}{self.sheet_tag}{self.pwr_n:02d}", x, y, val_off=vo, rot=rot)

    def wire(self, a, b):
        self.items.append(f"(wire (pts (xy {n(a[0])} {n(a[1])}) (xy {n(b[0])} {n(b[1])})) "
                          f"(stroke (width 0) (type default)) (uuid {U()}))")

    def label(self, name, p, ang):
        j = "left bottom" if ang == 0 else "right bottom"
        self.items.append(f"(label {q(name)} (at {n(p[0])} {n(p[1])} {ang}) (fields_autoplaced) "
                          f"{eff(j)} (uuid {U()}))")

    def glabel(self, name, p, ang):
        j = "left" if ang == 0 else "right"
        self.items.append(f"(global_label {q(name)} (shape passive) (at {n(p[0])} {n(p[1])} {ang}) (fields_autoplaced) "
                          f"{eff(j)} (uuid {U()})\n  (property \"Intersheetrefs\" \"${{INTERSHEET_REFS}}\" "
                          f"(at {n(p[0])} {n(p[1])} 0) {eff(j, hide=True)}))")

    def nc(self, p):
        self.items.append(f"(no_connect (at {n(p[0])} {n(p[1])}) (uuid {U()}))")

    def text(self, s, x, y, size=1.27, bold=False):
        self.items.append(f"(text {q(s)} (at {n(x)} {n(y)} 0) {eff('left top', size=size, bold=bold)} (uuid {U()}))")

    # pin + short wire + label, direction from pin side
    def stub_label(self, p, name, side, glob=False, length=G):
        dx = -length if side == "L" else length
        e = (p[0] + dx, p[1])
        self.wire(p, e)
        (self.glabel if glob else self.label)(name, e, 180 if side == "L" else 0)

    def stub_power(self, p, key, direction):
        d = {"U": (0, -G), "D": (0, G), "R": (G, 0), "L": (-G, 0)}[direction]
        e = (p[0] + d[0], p[1] + d[1])
        self.wire(p, e)
        self.power(key, *e)
        return e


def title_block(title, comment1, comment2=""):
    return (f'(title_block (title {q(title)}) (date {q(DATE)}) (rev {q(REV)}) (company "SuperPi Relay Box")\n'
            f'  (comment 1 {q(comment1)}) (comment 2 {q(comment2)}) (comment 3 "Drawing SPRB-SCH-001"))')


def lib_symbols(keys):
    return "(lib_symbols\n" + "\n".join(SYMS[k].sexpr(LIB + ":") for k in sorted(keys)) + "\n)"


def main():
    # =============================================================================
    # Sheet 1 (root)
    # =============================================================================
    S1 = Sheet(f"/{ROOT_UUID}")
    S1.sheet_tag = "1"

    # ---- J1 DC input + PWR_FLAGs ----------------------------------------------
    j1 = S1.place("Jack", "J1", 38.1, 45.72, value="5V 3A DC IN")
    S1.wire(j1["1"], (50.8, 43.18)); S1.power("+5V", 50.8, 43.18)
    S1.wire((50.8, 43.18), (63.5, 43.18)); S1.power("PWR_FLAG", 63.5, 43.18)
    S1.wire(j1["2"], (50.8, 48.26)); S1.power("GND", 50.8, 48.26)
    S1.wire((50.8, 48.26), (76.2, 48.26)); S1.power("PWR_FLAG", 76.2, 48.26)
    S1.text("5 V / 3 A regulated supply, centre positive.\nAdd a 3 A fuse at J1.", 30.48, 58.42)

    # ---- U1 W5100S-EVB-Pico -----------------------------------------------------
    UX, UY = 76.2, 152.4
    u1 = S1.place("Pico", "U1", UX, UY)
    S1.stub_label(u1["GP4"], "I2C_SDA", "L")
    S1.stub_label(u1["GP5"], "I2C_SCL", "L")
    # +5V -> VBUS (as built); VSYS left open (fed on-module from VBUS)
    vb = u1["VBUS"]
    S1.wire(vb, (104.14, vb[1])); S1.power("+5V", 104.14, vb[1])
    S1.nc(u1["VSYS"])
    # 3V3(OUT) -> +3V3 (+ PWR_FLAG not needed: power_out pin drives the net)
    p3 = u1["3V3(OUT)"]
    S1.wire(p3, (111.76, p3[1])); S1.power("+3V3", 111.76, p3[1])
    S1.stub_power(u1["38"], "GND", "D")
    S1.stub_power(u1["33"], "GND", "D")
    for nm in ["GP0", "GP1", "GP2", "GP3", "GP6", "GP7", "GP8", "GP9", "GP10", "GP11", "GP12", "GP13", "GP14",
               "GP15", "3V3_EN", "RUN", "ADC_VREF", "GP16/W5100S_MISO", "GP17/W5100S_CS", "GP18/W5100S_SCK",
               "GP19/W5100S_MOSI", "GP20/W5100S_RST", "GP21/W5100S_INT", "GP22", "GP26/ADC0", "GP27/ADC1",
               "GP28/ADC2"]:
        S1.nc(u1[nm])
    S1.text("RJ45 Ethernet and USB are on the U1 module.\nGP16-GP21 are used on-board by the W5100S.\n"
            "U1 is powered from +5V into VBUS (pin 40), as built.\nDo not plug in USB while J1 is powered: the J1\nsupply would back-feed the USB host's 5 V.",
            UX - 15.24, UY + 39.37)

    # ---- U2 / U3 MCP23017 -------------------------------------------------------
    for ref, (mx, my), addr, bits in (("U2", (162.56, 76.2), "0x27", "A2 A1 A0 = 1 1 1 (all open)"),
                                      ("U3", (162.56, 182.88), "0x26", "A2 A1 A0 = 1 1 0 (A0 shorted)")):
        u = S1.place("MCP", ref, mx, my, value=f"MCP23017_Board @{addr}")
        S1.stub_power(u["VCC"], "+5V", "U")
        S1.stub_power(u["GND"], "GND", "D")
        S1.stub_label(u["SDA"], "I2C_SDA", "L")
        S1.stub_label(u["SCL"], "I2C_SCL", "L")
        S1.nc(u["INTA"]); S1.nc(u["INTB"])
        base = EXP[ref]
        for i in range(8):
            S1.stub_label(u[f"PA{i}"], f"R{base + i + 1}_DRV", "R")
            S1.stub_label(u[f"PB{i}"], f"R{base + 9 + i}_DRV", "R")
        S1.text(f"I2C address {addr}\n{bits}", mx - 10.16, my + 34.29)

    # ---- K1..K4 relay modules -----------------------------------------------------
    for ref, (kx, ky) in (("K1", (259.08, 71.12)), ("K2", (350.52, 71.12)),
                          ("K3", (259.08, 172.72)), ("K4", (350.52, 172.72))):
        k = S1.place("Relay", ref, kx, ky, value="Relay_Module_8CH 5V")
        S1.stub_power(k["VCC"], "+5V", "U")
        S1.stub_power(k["JD-VCC"], "+5V", "U")
        S1.stub_power(k["GND"], "GND", "D")
        for ch in range(1, 9):
            r = R_OUT[ref][ch - 1]
            S1.stub_label(k[f"IN{ch}"], f"R{r}_DRV", "L")
            S1.nc(k[f"CH{ch}_NC"])
            S1.stub_label(k[f"CH{ch}_COM"], f"R{r}_COM", "R", glob=True)
            S1.stub_label(k[f"CH{ch}_NO"], f"R{r}_NO", "R", glob=True)

    # ---- sheet symbol for sheet 2 -------------------------------------------------
    SX, SY, SW, SH = 322.58, 220.98, 50.8, 15.24
    S1.items.append(
        f'(sheet (at {n(SX)} {n(SY)}) (size {n(SW)} {n(SH)}) (fields_autoplaced)\n'
        f'  (stroke (width 0.1524) (type solid)) (fill (color 0 0 0 0.0000))\n  (uuid {SUB_SHEET_UUID})\n'
        f'  (property "Sheetname" "Relay Outputs" (at {n(SX)} {n(SY - 0.7)} 0) {eff("left bottom")})\n'
        f'  (property "Sheetfile" "relay_outputs.kicad_sch" (at {n(SX)} {n(SY + SH + 0.6)} 0) {eff("left top")})\n'
        f'  (instances (project {q(PROJECT)} (path "/{ROOT_UUID}" (page "2"))))\n)')
    S1.text("Relay contacts R1-R32 (COM / NO) -> J2 DRC16 70P\nvia global labels Rn_COM / Rn_NO.", SX, SY + SH + 5.08)

    # ---- notes ------------------------------------------------------------------
    S1.text("CHANNEL MAP (firmware reference)", 20.32, 205.74, size=1.778, bold=True)
    S1.text("Board  Relays (CH1->CH8)  Expander  Addr  Port (CH1->CH8)\n"
            "K1     R8  -> R1          U2        0x27  GPA7 -> GPA0 (reversed)\n"
            "K2     R9  -> R16         U2        0x27  GPB0 -> GPB7\n"
            "K3     R24 -> R17         U3        0x26  GPA7 -> GPA0 (reversed)\n"
            "K4     R25 -> R32         U3        0x26  GPB0 -> GPB7\n"
            "Firmware: R1-R16 -> U2 (0x27), R17-R32 -> U3 (0x26); bit = (n - 1) mod 16\n"
            "(bits 0-7 = GPA0-7, bits 8-15 = GPB0-7). Net Rn_DRV drives relay n.", 20.32, 210.82)
    S1.text("NOTES", 20.32, 233.68, size=1.778, bold=True)
    S1.text("1. Relay inputs are ACTIVE-LOW: write 0 to energise a relay. Set all GPIOs HIGH before switching them to\n"
            "   outputs so relays stay off at power-up.\n"
            "2. U2/U3 run from +5V (J1), like the relay boards (VCC and JD-VCC), so an MCP HIGH output (5 V) fully\n"
            "   releases a relay. As built in every box since 2022. (On +3V3 the relays did not switch.)\n"
            "3. All 32 coils on at once draw about 2.4 A. +5V total about 2.6 A of the 3 A from J1.\n"
            "4. I2C: the MCP boards pull SDA/SCL up to their VCC (10k each), so the bus idles at 5 V into U1 GP4/GP5.\n"
            "   Proven in service, but the RP2040 is not rated for 5 V inputs: a 3.3/5 V I2C level shifter (e.g. PCA9306)\n"
            "   would put it within spec. Each MCP sinks at most about 29 mA.\n"
            "5. Address pads A0-A2 read 1 when open and 0 when shorted (base 0x20).\n"
            "6. R1-R32 = Relay 1-32 (output relay numbers, not resistors). NC contacts are not used.\n"
            "7. Footprints: U1 = RaspberryPi_Pico_Common_THT, J1 = BarrelJack_Horizontal. U2/U3, K1-K4 and J2 use\n"
            "   pin-header PLACEHOLDERS with the right pad count: replace them before laying out a PCB.", 20.32, 238.76)

    # =============================================================================
    # Sheet 2 (relay outputs)
    # =============================================================================
    S2 = Sheet(f"/{ROOT_UUID}/{SUB_SHEET_UUID}")
    S2.sheet_tag = "2"
    pin_net = {}
    for r, (c, o) in J2_MAP.items():
        pin_net[c] = f"R{r}_COM"; pin_net[o] = f"R{r}_NO"
    assert len(pin_net) == 64
    unused = sorted(set(range(1, 71)) - set(pin_net))
    j2 = S2.place("DRC16", "J2", 190.5, 139.7, value="DRC16 70P")
    for pnum in range(1, 71):
        p = j2[str(pnum)]
        side = "L" if pnum <= 35 else "R"
        if pnum in pin_net:
            S2.stub_label(p, pin_net[pnum], side, glob=True)
        else:
            S2.nc(p)
    src = {r: (k, ch) for k, lst in R_OUT.items() for ch, r in enumerate(lst, 1)}
    table = "Relay  Board/CH  COM  NO\n" + "\n".join(
        f"R{r:<5} {src[r][0]} CH{src[r][1]:<3} {J2_MAP[r][0]:<4} {J2_MAP[r][1]}" for r in range(1, 33))
    S2.text("J2 PINOUT (DRC16 70P)", 254.0, 45.72, size=1.778, bold=True)
    S2.text(table + f"\n\nUnused pins: {', '.join(map(str, unused))} (no connect)", 254.0, 50.8)
    S2.text("NOTES", 30.48, 45.72, size=1.778, bold=True)
    S2.text("1. Each relay's COM and NO go to J2. NC terminals are not used.\n"
            "2. Global labels Rn_COM / Rn_NO connect to relay n on the K1-K4 modules (sheet 1).\n"
            "3. Relay contacts are rated 10 A 250 VAC / 30 VDC. Load current is also limited by J2's\n"
            "   per-pin rating and the wiring. Check the DRC16 datasheet and derate before switching mains.\n"
            "4. J2 pin numbers follow the connector's own numbering. Check against the DRC16 datasheet.\n"
            "5. J2 footprint is a 2x35 2.54 mm header PLACEHOLDER: replace it with the real DRC16 70P footprint.",
            30.48, 50.8)


    # =============================================================================
    # Write files
    # =============================================================================
    def write_sch(fname, file_uuid, sheet, title, c1, c2, root):
        body = "\n".join(sheet.items)
        tail = '\n(sheet_instances (path "/" (page "1")))' if root else ""
        txt = (f'(kicad_sch (version 20230121) (generator eeschema)\n(uuid {file_uuid})\n(paper "A3")\n'
               f'{title_block(title, c1, c2)}\n{lib_symbols(sheet.used)}\n{body}{tail}\n)\n')
        with open(os.path.join(OUT, fname), "w") as f:
            f.write(txt)


    write_sch(f"{PROJECT}.kicad_sch", ROOT_UUID, S1, "SuperPi Relay Box - 32-Channel Ethernet Relay Controller",
              "Sheet 1: controller, I/O expanders, relay modules",
              "W5100S-EVB-Pico, 2x MCP23017 (5 V), 4x 8-ch relay", True)
    write_sch("relay_outputs.kicad_sch", SUB_FILE_UUID, S2, "SuperPi Relay Box - Relay Outputs",
              "Sheet 2: relay contacts to J2 (DRC16 70P)", "", False)

    with open(os.path.join(OUT, f"{LIB}.kicad_sym"), "w") as f:
        f.write('(kicad_symbol_lib (version 20220914) (generator kicad_symbol_editor)\n' +
                "\n".join(SYMS[k].sexpr() for k in SYMS) + "\n)\n")

    with open(os.path.join(OUT, "sym-lib-table"), "w") as f:
        f.write('(sym_lib_table\n  (version 7)\n  (lib (name "SuperPi")(type "KiCad")(uri "${KIPRJMOD}/SuperPi.kicad_sym")'
                '(options "")(descr "SuperPi Relay Box project symbols"))\n)\n')

    pro = {
        "board": {}, "boards": [], "cvpcb": {"equivalence_files": []},
        "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
        "meta": {"filename": f"{PROJECT}.kicad_pro", "version": 1},
        "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
        "sheets": [[ROOT_UUID, "Root"], [SUB_SHEET_UUID, "Relay Outputs"]],
        "text_variables": {},
    }
    with open(os.path.join(OUT, f"{PROJECT}.kicad_pro"), "w") as f:
        json.dump(pro, f, indent=2)

    print("wrote", ", ".join([f"{PROJECT}.kicad_pro", f"{PROJECT}.kicad_sch", "relay_outputs.kicad_sch",
                              f"{LIB}.kicad_sym", "sym-lib-table"]))


if __name__ == "__main__":
    main()
