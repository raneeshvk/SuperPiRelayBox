#!/usr/bin/env python3
"""Generate the SuperPi Relay Box schematic (A3 landscape) as PDF, SVG and PNG.

Run:  python3 make_schematic.py
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, Polygon
from matplotlib.backends.backend_pdf import PdfPages

OUT = os.path.dirname(os.path.abspath(__file__))
BASENAME = "SuperPi_RelayBox_Schematic"

# ---- style (KiCad-like) ----------------------------------------------------
C_BODY = "#840000"; C_FILL = "#FFFFC2"; C_PIN = "#840000"
C_PNAME = "#006464"; C_PNUM = "#A90000"; C_WIRE = "#009600"
C_REF = "#006464"; C_FRAME = "#840000"; C_TXT = "#000000"; C_NOTE = "#00008B"
LW_BODY = 0.9; LW_WIRE = 0.8; LW_PIN = 0.8
FONT = "DejaVu Sans"
MM = 72 / 25.4  # points per mm

W, H = 420.0, 297.0
REV = "N"
SHEETS = 2
fig = ax = None


def new_sheet():
    global fig, ax
    fig = plt.figure(figsize=(W / 25.4, H / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W); ax.set_ylim(0, H); ax.set_aspect("equal"); ax.axis("off")
    return fig


def T(x, y, s, size=2.0, color=C_TXT, ha="left", va="center", rot=0, weight="normal", family=FONT, style="normal"):
    ax.text(x, y, s, fontsize=size * MM, color=color, ha=ha, va=va, rotation=rot,
            fontweight=weight, family=family, fontstyle=style, zorder=6)


def line(pts, color=C_WIRE, lw=LW_WIRE, ls="-"):
    xs, ys = zip(*pts)
    ax.plot(xs, ys, color=color, lw=lw, ls=ls, solid_capstyle="round", solid_joinstyle="round")


def wire(*pts):
    line(pts)


def dot(x, y):
    ax.add_patch(Circle((x, y), 0.65, color=C_WIRE, zorder=5))


def body(x0, y0, x1, y1):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=C_FILL, ec=C_BODY, lw=LW_BODY, zorder=1))


def pin(x, y, side, name, num=None, L=4.0, name_size=1.9):
    """(x,y) = point on the body edge. side: 'L','R','U','D' = direction the pin sticks out.
    Returns the outer end point (connection point)."""
    dx, dy = {"L": (-L, 0), "R": (L, 0), "U": (0, L), "D": (0, -L)}[side]
    ex, ey = x + dx, y + dy
    line([(x, y), (ex, ey)], color=C_PIN, lw=LW_PIN)
    if side == "L":
        T(x + 1.0, y, name, name_size, C_PNAME, "left")
        if num is not None: T(x - L / 2, y + 0.9, str(num), 1.5, C_PNUM, "center", "bottom")
    elif side == "R":
        T(x - 1.0, y, name, name_size, C_PNAME, "right")
        if num is not None: T(x + L / 2, y + 0.9, str(num), 1.5, C_PNUM, "center", "bottom")
    elif side == "U":
        T(x, y - 1.0, name, name_size, C_PNAME, "center", "top")
        if num is not None: T(x + 0.8, y + L / 2, str(num), 1.5, C_PNUM, "left", "center")
    else:
        T(x, y + 1.0, name, name_size, C_PNAME, "center", "bottom")
        if num is not None: T(x + 0.8, y - L / 2, str(num), 1.5, C_PNUM, "left", "center")
    return ex, ey


def pwr(x, y, name, up=True):
    """Power flag (bar + name) attached at (x,y)."""
    s = 1 if up else -1
    line([(x, y), (x, y + 2.5 * s)], color=C_BODY, lw=LW_PIN)
    line([(x - 1.8, y + 2.5 * s), (x + 1.8, y + 2.5 * s)], color=C_BODY, lw=1.1)
    T(x, y + 3.3 * s, name, 1.9, C_BODY, "center", "bottom" if up else "top", weight="bold")


def gnd(x, y):
    line([(x, y), (x, y - 2.0)], color=C_BODY, lw=LW_PIN)
    for i, w in enumerate((2.0, 1.3, 0.6)):
        yy = y - 2.0 - i * 0.7
        line([(x - w, yy), (x + w, yy)], color=C_BODY, lw=LW_PIN)


def glabel(x, y, name, direction="R"):
    """Global net label, pointed end at (x,y) facing the wire."""
    h = 1.6; tw = 1.25 * len(name) + 2.0
    if direction == "R":   # wire comes from the left
        pts = [(x, y), (x + h, y + h), (x + h + tw, y + h), (x + h + tw, y - h), (x + h, y - h)]
        T(x + h + tw / 2, y, name, 1.8, C_BODY, "center", weight="bold")
    else:
        pts = [(x, y), (x - h, y + h), (x - h - tw, y + h), (x - h - tw, y - h), (x - h, y - h)]
        T(x - h - tw / 2, y, name, 1.8, C_BODY, "center", weight="bold")
    ax.add_patch(Polygon(pts, closed=True, fc="white", ec=C_BODY, lw=LW_PIN, zorder=3))


def noconnect(x, y):
    d = 1.0
    line([(x - d, y - d), (x + d, y + d)], color="#0000C8", lw=0.9)
    line([(x - d, y + d), (x + d, y - d)], color="#0000C8", lw=0.9)


def ref(x, y, r, v, ha="left"):
    T(x, y + 2.4, r, 2.3, C_REF, ha, "bottom", weight="bold")
    T(x, y + 0.2, v, 1.9, C_REF, ha, "bottom")


def frame():
    ax.add_patch(Rectangle((5, 5), W - 10, H - 10, fc="none", ec=C_FRAME, lw=1.0))
    ax.add_patch(Rectangle((10, 10), W - 20, H - 20, fc="none", ec=C_FRAME, lw=1.2))
    ncol, rows = 8, "ABCDEF"
    for i in range(ncol):
        xa = 10 + i * (W - 20) / ncol
        if i:
            line([(xa, 5), (xa, 10)], C_FRAME, 0.6); line([(xa, H - 10), (xa, H - 5)], C_FRAME, 0.6)
        xc = xa + (W - 20) / ncol / 2
        T(xc, 7.5, str(i + 1), 2.2, C_FRAME, "center"); T(xc, H - 7.5, str(i + 1), 2.2, C_FRAME, "center")
    for j, r in enumerate(rows):
        ya = H - 10 - j * (H - 20) / len(rows)
        if j:
            line([(5, ya), (10, ya)], C_FRAME, 0.6); line([(W - 10, ya), (W - 5, ya)], C_FRAME, 0.6)
        yc = ya - (H - 20) / len(rows) / 2
        T(7.5, yc, r, 2.2, C_FRAME, "center"); T(W - 7.5, yc, r, 2.2, C_FRAME, "center")


def title_block(doc, sheet):
    TX0, TY0, TX1, TY1 = 302.0, 10.0, 410.0, 50.0
    ax.add_patch(Rectangle((TX0, TY0), TX1 - TX0, TY1 - TY0, fc="white", ec=C_FRAME, lw=1.0, zorder=4))
    for y in (40.0, 26.0, 18.0):
        line([(TX0, y), (TX1, y)], C_FRAME, 0.6)
    line([(356, 10), (356, 26)], C_FRAME, 0.6); line([(383, 10), (383, 18)], C_FRAME, 0.6)
    T(TX0 + 2, 47.5, "PROJECT", 1.4, C_FRAME, va="center")
    T(TX0 + 2, 43.3, "SuperPi Relay Box", 3.2, C_TXT, weight="bold")
    T(TX0 + 2, 37.5, "TITLE", 1.4, C_FRAME)
    T(TX0 + 2, 33.0, "32-Channel Ethernet Relay Controller", 2.6, C_TXT, weight="bold")
    T(TX0 + 2, 28.6, "W5100S-EVB-Pico  ·  2× MCP23017 (5 V)  ·  4× 8-Ch Relay", 1.8, C_TXT)
    T(TX0 + 2, 24.3, "DOCUMENT", 1.4, C_FRAME); T(TX0 + 2, 20.6, doc, 1.9, C_TXT)
    T(358, 24.3, "DATE", 1.4, C_FRAME); T(358, 20.6, "2026-11-26", 1.9, C_TXT)
    T(TX0 + 2, 16.3, "SIZE", 1.4, C_FRAME); T(TX0 + 2, 12.6, "A3", 2.0, C_TXT, weight="bold")
    T(TX0 + 14, 16.3, "DWG", 1.4, C_FRAME); T(TX0 + 14, 12.6, "SPRB-SCH-001", 1.9, C_TXT)
    T(358, 16.3, "REV", 1.4, C_FRAME); T(358, 12.6, REV, 2.0, C_TXT, weight="bold")
    T(385, 16.3, "SHEET", 1.4, C_FRAME); T(385, 12.6, f"{sheet} of {SHEETS}", 1.9, C_TXT)


# ======================================================================
# SHEET 1 — controller, expanders, relay modules
# ======================================================================
pages = []
pages.append(new_sheet())
frame()

# ---- relay modules ----------------------------------------------------------
PITCH = 4.0
RX0, RX1 = 239.0, 299.0          # relay body x-extent
RELAY_TOPS = {"K1": 276, "K2": 211, "K3": 146, "K4": 81}
# output circuit numbers, indexed CH1..CH8
R_OUT = {"K1": list(range(8, 0, -1)), "K2": list(range(9, 17)),
         "K3": list(range(24, 16, -1)), "K4": list(range(25, 33))}


def in_rows(yt):
    return [yt - 11 - PITCH * i for i in range(8)]


def relay(refdes, yt):
    yb = yt - 47
    body(RX0, yb, RX1, yt)
    # isolation barrier
    bx = 262
    line([(bx, yb + 1), (bx, yt - 1)], color="#7F7F7F", lw=0.6, ls=(0, (3, 2)))
    T(bx + 1.2, yb + 14, "OPTO ISOLATION", 1.4, "#7F7F7F", "center", rot=90)
    # inputs
    ends = []
    for i, y in enumerate(in_rows(yt)):
        ends.append(pin(RX0, y, "L", f"IN{i+1}"))
    # power pins
    vx, jx = 247, 272
    e = pin(vx, yt, "U", "VCC"); pwr(*e, "+5V")
    e = pin(jx, yt, "U", "JD-VCC"); pwr(*e, "+5V")
    e = pin(vx, yb, "D", "GND"); gnd(*e)
    # contact terminals
    cols = {"NC": 282.5, "COM": 288.5, "NO": 294.5}
    for n, cx in cols.items():
        T(cx, yt - 7.0, n, 1.5, C_PNAME, "center", weight="bold")
    T(276.6, yt - 7.0, "RELAY", 1.4, C_NOTE, "center", weight="bold")
    for i, y in enumerate(in_rows(yt)):
        T(265.0, y, f"CH{i+1}", 1.6, C_PNAME, "left")
        rx, rw = 276.6, 3.4
        ax.add_patch(Rectangle((rx - rw / 2 - 0.3, y - 1.3), rw + 0.6, 2.6, fc="white", ec=C_NOTE, lw=0.5, zorder=3))
        T(rx, y, f"R{R_OUT[refdes][i]}", 1.6, C_NOTE, "center", weight="bold")
        for cx in cols.values():
            ax.add_patch(Circle((cx, y), 0.8, fc="white", ec=C_BODY, lw=0.6, zorder=3))
    T(288.5, yb + 3.0, "COM / NO → J2 (sheet 2)", 1.4, C_NOTE, "center", style="italic")
    ref(276.5, yt + 0.6, refdes, "8-Ch Relay Module, 5 V, 10 A")
    return ends


relay_in = {k: relay(k, yt) for k, yt in RELAY_TOPS.items()}

# ---- MCP23017 expanders ----------------------------------------------------
MX0, MX1 = 165.0, 200.0


def mcp(refdes, ka, kb, addr, a_bits, src, vcc_y, sda_y, scl_y, gnd_y, rev_a=False, rev_b=False):
    rows_a, rows_b = in_rows(RELAY_TOPS[ka]), in_rows(RELAY_TOPS[kb])
    yt, yb = rows_a[0] + 7, rows_b[-1] - 6
    body(MX0, yb, MX1, yt)
    ref(MX0, yt + 0.6, refdes, "MCP23017 I/O Expander (Waveshare)")
    for i, y in enumerate(rows_a):   # row i is wired to relay IN(i+1)
        e = pin(MX1, y, "R", f"GPA{7 - i if rev_a else i}")
        wire(e, relay_in[ka][i])
    for i, y in enumerate(rows_b):
        e = pin(MX1, y, "R", f"GPB{7 - i if rev_b else i}")
        wire(e, relay_in[kb][i])
    T(MX1 + 18, rows_a[0] + 2.2, f"→ {ka} IN1…IN8", 1.6, C_NOTE, "center", "bottom", style="italic")
    T(MX1 + 18, rows_b[0] + 2.2, f"→ {kb} IN1…IN8", 1.6, C_NOTE, "center", "bottom", style="italic")
    ev = pin(MX0, vcc_y, "L", "VCC")
    pwr(*ev, "+5V")
    es = pin(MX0, sda_y, "L", "SDA")
    ec = pin(MX0, scl_y, "L", "SCL")
    eg = pin(MX0, gnd_y, "L", "GND")
    wire(eg, (eg[0] - 3, eg[1])); gnd(eg[0] - 3, eg[1])
    pin(MX0, (scl_y + gnd_y) / 2 + 9, "L", "INTA"); noconnect(MX0 - 4, (scl_y + gnd_y) / 2 + 9)
    pin(MX0, (scl_y + gnd_y) / 2 + 4, "L", "INTB"); noconnect(MX0 - 4, (scl_y + gnd_y) / 2 + 4)
    cy = (yt + yb) / 2
    T((MX0 + MX1) / 2, cy + 5, refdes, 2.6, C_REF, "center", weight="bold")
    T((MX0 + MX1) / 2, cy + 1, f"I²C addr {addr}", 1.9, C_TXT, "center")
    T((MX0 + MX1) / 2, cy - 2.5, f"A2 A1 A0 = {a_bits}", 1.7, C_TXT, "center")
    return es, ec


top_sda, top_scl = mcp("U2", "K1", "K2", "0x27", "1 1 1\n(all open)", "Waveshare board",
                     vcc_y=262, sda_y=252, scl_y=247, gnd_y=176, rev_a=True)
bot_sda, bot_scl = mcp("U3", "K3", "K4", "0x26", "1 1 0\n(A0 shorted)", "Waveshare board",
                     vcc_y=132, sda_y=122, scl_y=117, gnd_y=46, rev_a=True)

# ---- W5100S-EVB-Pico (U1) ---------------------------------------------------
UX0, UX1, UY0, UY1 = 45.0, 88.0, 100.0, 166.0
body(UX0, UY0, UX1, UY1)
ref(UX0, UY1 + 0.6, "U1", "W5100S-EVB-Pico  (RP2040 + W5100S Ethernet)")
T((UX0 + UX1) / 2, 142, "U1", 2.6, C_REF, "center", weight="bold")
T((UX0 + UX1) / 2, 138, "W5100S-EVB-Pico", 1.9, C_TXT, "center")
T((UX0 + UX1) / 2, 134.5, "GP16–GP21: SPI0 to W5100S", 1.5, "#555555", "center")
T((UX0 + UX1) / 2, 132, "(on-board, not available)", 1.5, "#555555", "center")
p_vbus = pin(UX1, 160, "R", "VBUS", 40)
p_vsys = pin(UX1, 154, "R", "VSYS", 39)
p_3v3 = pin(UX1, 148, "R", "3V3(OUT)", 36)
p_sda = pin(UX1, 125, "R", "GP4 / I2C0 SDA", 6)
p_scl = pin(UX1, 120, "R", "GP5 / I2C0 SCL", 7)
p_gnd = pin(UX1, 106, "R", "GND", 38)
p_eth = pin(UX0, 156, "L", "RJ45")
p_usb = pin(UX0, 110, "L", "USB")
T(p_eth[0] - 1, p_eth[1], "LAN ◂", 1.8, C_NOTE, "right", style="italic")
T(p_usb[0] - 1, p_usb[1], "PC / prog. ◂", 1.8, C_NOTE, "right", style="italic")
noconnect(*p_vsys)
# 3V3 out -> +3V3 net
wire(p_3v3, (100, 148)); glabel(100, 148, "+3V3")
# +5V -> VBUS (as built)
wire(p_vbus, (106, 160)); pwr(106, 160, "+5V")
T(108, 160, "5 V in via VBUS (as built)", 1.5, C_NOTE, "left", style="italic")
# GND
wire(p_gnd, (96, 106)); gnd(96, 106)

# ---- I2C bus (pulled up to 5 V by the MCP boards) -------------------------------------------------------
SDA_X, SCL_X = 140.0, 146.0
wire(p_sda, (SDA_X, p_sda[1])); wire(p_scl, (SCL_X, p_scl[1]))
wire((SDA_X, bot_sda[1]), (SDA_X, top_sda[1]))
wire((SCL_X, bot_scl[1]), (SCL_X, top_scl[1]))
wire((SDA_X, top_sda[1]), top_sda); wire((SDA_X, bot_sda[1]), bot_sda)
wire((SCL_X, top_scl[1]), top_scl); wire((SCL_X, bot_scl[1]), bot_scl)
dot(SDA_X, p_sda[1]); dot(SCL_X, p_scl[1])
T(116, p_sda[1] + 0.8, "I2C_SDA", 1.7, C_WIRE, "center", "bottom", weight="bold")
T(116, p_scl[1] - 0.8, "I2C_SCL", 1.7, C_WIRE, "center", "top", weight="bold")
T(SDA_X - 1, 190, "I2C_SDA (5 V pull-ups on U2/U3)", 1.6, C_WIRE, "center", rot=90, weight="bold")
T(SCL_X + 1.6, 190, "I2C_SCL", 1.6, C_WIRE, "center", rot=90, weight="bold")
T(116, 100, "I²C0 · 100/400 kHz · pulled up to 5 V by U2/U3", 1.6, C_NOTE, "center", style="italic")

# ---- J1 DC power input ------------------------------------------------------
JX0, JX1, JY0, JY1 = 28.0, 46.0, 244.0, 266.0
body(JX0, JY0, JX1, JY1)
ref(JX0, JY1 + 0.6, "J1", "DC Barrel Jack 5.5×2.1 mm")
T((JX0 + JX1) / 2, 255, "5 V DC\nIN", 1.9, C_TXT, "center")
j_p = pin(JX1, 261, "R", "+", 1)
j_n = pin(JX1, 249, "R", "−", 2)
wire(j_p, (62, 261)); pwr(62, 261, "+5V")
wire(j_n, (62, 249)); gnd(62, 249)
T(54, 238, "5 V / 3 A regulated supply (centre +)", 1.6, C_NOTE, "left", style="italic")

# ---- notes ------------------------------------------------------------------
NX0, NY1 = 313.0, 283.0
ax.add_patch(Rectangle((NX0 - 3, 169), 98, NY1 - 166, fc="none", ec="#7F7F7F", lw=0.5))
T(NX0, NY1 - 2, "CHANNEL MAP  (firmware reference)", 2.1, C_TXT, "left", "top", weight="bold")
rows_tbl = [("Board", "Relay (CH1→8)", "Exp.", "Addr", "Port (CH1 → CH8)"),
            ("K1", "R8 → R1", "U2", "0x27", "GPA7 → GPA0 *"),
            ("K2", "R9 → R16", "U2", "0x27", "GPB0 → GPB7"),
            ("K3", "R24 → R17", "U3", "0x26", "GPA7 → GPA0 *"),
            ("K4", "R25 → R32", "U3", "0x26", "GPB0 → GPB7")]
cx = [NX0, NX0 + 12, NX0 + 34, NX0 + 46, NX0 + 60]
for r, row in enumerate(rows_tbl):
    y = NY1 - 8 - r * 3.4
    for c, s in enumerate(row):
        T(cx[c], y, s, 1.8, C_TXT, "left", weight="bold" if r == 0 else "normal",
          family="DejaVu Sans Mono" if r else FONT)
line([(NX0, NY1 - 9.8), (NX0 + 90, NY1 - 9.8)], "#7F7F7F", 0.4)
T(NX0, NY1 - 26.2, "* GPA reversed on K1/K3. GPB straight on K2/K4.", 1.6, C_NOTE, "left", style="italic")
T(NX0, NY1 - 29.6, "Firmware: R1–R16 → U2 (0x27), R17–R32 → U3 (0x26); bit = (n − 1) mod 16", 1.6, C_NOTE, "left", style="italic")
T(NX0, NY1 - 33.0, "(bits 0–7 = GPA0–7, bits 8–15 = GPB0–7).", 1.6, C_NOTE, "left", style="italic")

notes = [
    "NOTES",
    "1. Relay inputs are ACTIVE-LOW: write 0 to energise a relay. Set all GPIOs",
    "   HIGH before switching them to outputs so relays stay off at power-up.",
    "2. U2/U3 run from +5V (J1), like the relay boards (VCC and JD-VCC), so",
    "   an MCP HIGH output (5 V) fully releases a relay. As built in every",
    "   box since 2022. (On +3V3 the relays did not switch.)",
    "3. All 32 coils on at once draw about 2.4 A. J1 is 5 V / 3 A.",
    "4. I²C: the MCP boards pull SDA/SCL up to their VCC (10k), so the bus",
    "   idles at 5 V into U1 GP4/GP5. Proven in service; the RP2040 is not",
    "   rated for 5 V inputs, so a 3.3/5 V I²C level shifter would put it",
    "   within spec.",
    "   Each MCP sinks ≤ 16 × 1.8 mA ≈ 29 mA from the relay inputs, which is",
    "   within its limits (25 mA per pin, 150 mA total).",
    "5. All GND nets are common (J1−, U1 pin 38, U2, U3, K1–K4 GND).",
    "6. U1 is powered from +5V into VBUS (pin 40). Do not plug in USB while",
    "   J1 is powered: the J1 supply would back-feed the USB host's 5 V.",
    "7. Address pads A0–A2 read 1 when open and 0 when shorted (base 0x20).",
    "8. R1–R32 = Relay 1–32 (output relay numbers, not resistors).",
    "9. COM and NO of R1–R32 go to J2 (DRC16 70P). See sheet 2.",
]
for i, s in enumerate(notes):
    bold = s == "NOTES"
    T(NX0, NY1 - 39 - i * 3.65, s, 1.75, C_TXT, "left", "top", weight="bold" if bold else "normal")

# ---- power budget -----------------------------------------------------------
PX0, PY1 = 18.0, 80.0
ax.add_patch(Rectangle((PX0 - 3, 40), 110, PY1 - 36, fc="none", ec="#7F7F7F", lw=0.5))
T(PX0, PY1 - 2, "POWER BUDGET  (approx.)", 2.1, C_TXT, "left", "top", weight="bold")
pb = [("Rail", "Source", "Loads", "Max"),
      ("+5V", "J1 (5 V / 3 A)", "32 relay coils ≈ 75 mA ea.", "≈ 2.4 A"),
      ("", "", "U1 via VBUS (pin 40)", "≈ 0.15 A"),
      ("", "", "32 relay opto inputs", "≈ 0.06 A"),
      ("", "", "U2 + U3", "≈ 2 mA"),
      ("+3V3", "U1 3V3(OUT), ≤ 300 mA", "U1 on-board only", "—"),
      ("GND", "common", "all modules", "—")]
pcx = [PX0, PX0 + 13, PX0 + 50, PX0 + 88]
for r, row in enumerate(pb):
    y = PY1 - 9 - r * 3.6
    for c, t in enumerate(row):
        T(pcx[c], y, t, 1.75, C_TXT, "left", weight="bold" if r == 0 else "normal")
line([(PX0, PY1 - 10.9), (PX0 + 102, PY1 - 10.9)], "#7F7F7F", 0.4)
T(PX0, PY1 - 34.5, "+5V total ≈ 2.6 A of 3 A available. Add a 3 A fuse at J1.", 1.7, C_NOTE, "left", style="italic")

title_block("Main schematic", 1)

# ======================================================================
# SHEET 2 — relay contacts and J2 output connector
# ======================================================================
# relay n -> (COM pin, NO pin) on J2
J2_MAP = {1: (50, 64), 2: (65, 66), 3: (51, 52), 4: (37, 38), 5: (67, 68), 6: (53, 54),
          7: (69, 70), 8: (55, 56), 9: (13, 14), 10: (27, 28), 11: (41, 42), 12: (11, 12),
          13: (25, 26), 14: (39, 40), 15: (9, 10), 16: (23, 24), 17: (57, 58), 18: (43, 44),
          19: (29, 30), 20: (59, 60), 21: (45, 46), 22: (61, 62), 23: (47, 48), 24: (49, 63),
          25: (5, 6), 26: (19, 20), 27: (33, 34), 28: (3, 4), 29: (17, 18), 30: (31, 32),
          31: (1, 2), 32: (15, 16)}
PIN_NET = {}
for n, (c, o_) in J2_MAP.items():
    PIN_NET[c] = f"R{n}_COM"; PIN_NET[o_] = f"R{n}_NO"
assert len(PIN_NET) == 64
J2_UNUSED = sorted(set(range(1, 71)) - set(PIN_NET))
R_SRC = {}   # relay n -> (board, channel)
for k, lst in R_OUT.items():
    for ch, n in enumerate(lst, 1):
        R_SRC[n] = (k, ch)

pages.append(new_sheet())
frame()


def contact(xc, y, n):
    """SPDT relay contact drawn de-energised (COM-NC closed). COM at (xc, y)."""
    k, ch = R_SRC[n]
    # common pivot + blade resting on NC
    ax.add_patch(Circle((xc, y), 0.7, fc="white", ec=C_BODY, lw=LW_PIN, zorder=4))
    line([(xc + 0.6, y - 0.1), (xc + 10.6, y - 1.6)], C_BODY, 1.0)
    # NC fixed contact (unused)
    line([(xc + 10.0, y - 2.2), (xc + 10.0, y - 1.6), (xc + 15.0, y - 1.6)], C_BODY, LW_PIN)
    noconnect(xc + 15.0, y - 1.6)
    T(xc + 12.5, y - 2.4, "NC", 1.3, C_PNAME, "center", "top")
    # NO fixed contact
    line([(xc + 10.0, y + 4.3), (xc + 10.0, y + 3.5), (xc + 15.0, y + 3.5)], C_BODY, LW_PIN)
    T(xc + 12.5, y + 4.3, "NO", 1.3, C_PNAME, "center", "bottom")
    # nets
    wire((xc - 0.7, y), (xc - 4, y)); glabel(xc - 4, y, f"R{n}_COM", "L")
    T(xc - 2.3, y + 0.5, "COM", 1.3, C_PNAME, "center", "bottom")
    wire((xc + 15.0, y + 3.5), (xc + 19, y + 3.5)); glabel(xc + 19, y + 3.5, f"R{n}_NO", "R")
    # reference
    T(xc + 5.0, y + 7.6, f"R{n}", 2.2, C_NOTE, "center", "bottom", weight="bold")
    T(xc + 5.0, y - 4.6, f"{k} CH{ch}", 1.6, C_REF, "center", "top")


T(18, 280, "RELAY CONTACTS  (shown de-energised: COM–NC closed)", 2.3, C_TXT, "left", "center", weight="bold")
COLW, ROWH, Y0 = 58.0, 24.5, 262.0
for c in range(4):
    x0 = 18 + c * COLW
    k = {0: "K1", 1: "K2", 2: "K3", 3: "K4"}[c]
    T(x0 + 22, Y0 + 11, f"{k}   (R{8*c+1}–R{8*c+8})", 2.0, C_REF, "center", "bottom", weight="bold")
    for r in range(8):
        contact(x0 + 18, Y0 - r * ROWH, 8 * c + r + 1)

# J2 connector
JP = 5.6
J2X0, J2X1 = 282.0, 298.0
j2_top = 268.0
rows_y = [j2_top - i * JP for i in range(35)]
body(J2X0, rows_y[-1] - 4, J2X1, j2_top + 4)
ref(J2X0 - 6, j2_top + 4.6, "J2", "DRC16 70P — relay outputs")
T((J2X0 + J2X1) / 2, (j2_top + rows_y[-1]) / 2, "DRC16  70P", 2.0, C_TXT, "center", rot=90, weight="bold")
for i, y in enumerate(rows_y):
    for side, pnum, x in (("L", i + 1, J2X0), ("R", i + 36, J2X1)):
        e = pin(x, y, side, "", pnum)
        if pnum in PIN_NET:
            glabel(e[0], e[1], PIN_NET[pnum], side)
        else:
            noconnect(*e)

# pinout table
TBX, TBY = 330.0, 283.0
ax.add_patch(Rectangle((TBX - 3, 92), 82, TBY - 89, fc="none", ec="#7F7F7F", lw=0.5))
T(TBX, TBY - 2, "J2 PINOUT  (DRC16 70P)", 2.1, C_TXT, "left", "top", weight="bold")
hdr = ("Relay", "Board / CH", "COM", "NO")
tcx = [TBX, TBX + 14, TBX + 44, TBX + 60]
for c, t in enumerate(hdr):
    T(tcx[c], TBY - 9, t, 1.8, C_TXT, "left", weight="bold")
line([(TBX, TBY - 10.9), (TBX + 74, TBY - 10.9)], "#7F7F7F", 0.4)
for n in range(1, 33):
    y = TBY - 13.5 - (n - 1) * 5.15
    k, ch = R_SRC[n]
    for c, t in enumerate((f"R{n}", f"{k} CH{ch}", str(J2_MAP[n][0]), str(J2_MAP[n][1]))):
        T(tcx[c], y, t, 1.75, C_NOTE if c == 0 else C_TXT, "left",
          weight="bold" if c == 0 else "normal", family="DejaVu Sans Mono")
    if n % 8 == 0 and n < 32:
        line([(TBX, y - 2.6), (TBX + 74, y - 2.6)], "#BBBBBB", 0.3)
T(TBX, 96.5, "Unused: " + ", ".join(map(str, J2_UNUSED)) + " (no connect)", 1.7, C_TXT, "left", weight="bold")

notes2 = [
    "NOTES",
    "1. Each relay's COM and NO go to J2. NC terminals are not used.",
    "2. Contacts are shown de-energised. Writing 0 to the relay's GPIO energises it and closes COM–NO",
    "   (see sheet 1, note 1).",
    "3. Relay contacts are rated 10 A 250 VAC / 30 VDC. Load current is also limited by J2's",
    "   per-pin rating and the wiring. Check the DRC16 datasheet and derate before switching mains.",
    "4. J2 pin numbers follow the connector's own numbering. Check against the DRC16 datasheet.",
]
for i, t in enumerate(notes2):
    T(18, 50 - i * 3.65, t, 1.75, C_TXT, "left", "top", weight="bold" if i == 0 else "normal")
title_block("Relay outputs — J2 connector", 2)

# ---- save -------------------------------------------------------------------
with PdfPages(os.path.join(OUT, f"{BASENAME}.pdf")) as pdf:
    for f in pages:
        pdf.savefig(f)
for i, f in enumerate(pages, 1):
    for ext in ("svg", "png"):
        f.savefig(os.path.join(OUT, f"{BASENAME}_Sheet{i}.{ext}"), dpi=200 if ext == "png" else None)
print("written:", f"{BASENAME}.pdf ({len(pages)} sheets) + per-sheet SVG/PNG")
