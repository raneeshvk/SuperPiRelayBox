// RelayBox Tester: 3D-printed case for the carrier PCB (RelayBoxTester/pcb, Rev B, 140 x 118 mm)
//
// Parts (select with -D 'part="..."', see export_stl.sh):
//   base      tray with PCB standoffs and the side openings (USB-C, power switch, RJ45, cable exit)
//   lid       top with the LCD window, button holes, charge-LED window, the PCB clamp posts, LiPo hold-down ribs
//             and the cable clamp tongue
//   button    plunger for a 13 mm tactile switch (print 3: UP, NEXT, START)
//   retainer  clamp bar that holds the LCD module in the lid (2x M2.5 x 6 self-tapping screws)
//   assembly  everything in place, for viewing
//
// Fastening: 4x M3 x 12 screws from below, through the base standoffs and the PCB's corner holes, into
// M3 heat-set inserts (4.0 mm hole, 5.7 mm long) in the lid posts. The one set of screws holds base,
// PCB and lid together.
//
// All positions are in PCB coordinates (mm, origin at the board's top-left corner, y pointing down, as
// in KiCad), so they can be checked against RelayBoxTesterPCB.kicad_pcb.

part = "assembly";
cable = "round";        // DRC16 cable through the bottom wall: "ribbon" (70-way flat) or "round" (sleeved bundle)

$fn = 48;

// ---- board and stack-up --------------------------------------------------------------------------
BW = 124; BH = 102;              // PCB size (Rev D)
PCB_T = 1.6;
HOLES = [[4, 4], [121.3, 4], [4, 70], [121.3, 98]];   // bottom-left screw sits above J1

WALL = 2.4;                       // side wall
GAP = 0.5;                        // PCB to wall clearance
FLOOR = 2.0;
STANDOFF = 5.0;                   // PCB bottom above the floor (THT leads need ~2 mm)
INNER_H = 24.0;                   // PCB top to lid underside: RJ45 on headers ~21, MCP23017 modules ~10,
                                  // LiPo hanging from the lid 11 (so 3.9 clear above the modules)
LID_T = 2.5;
R_OUT = 3.0;                      // corner radius

L = BW + 2 * (GAP + WALL);        // 145.8 outer length
D = BH + 2 * (GAP + WALL);        // 123.8 outer depth
Z_PCB = FLOOR + STANDOFF;         // PCB bottom
Z_TOP = Z_PCB + PCB_T;            // PCB top: heights of parts are measured from here
Z_WALL = Z_TOP + INNER_H;         // top of the base walls = lid underside

// board coordinates to case coordinates (case y points up, so the case seen from above matches the board render)
function cx(x) = WALL + GAP + x;
function cy(y) = WALL + GAP + BH - y;

// ---- parts on the board (from the PCB file, Rev D) -----------------------------------------------
// Walls: charger USB-C on the left, power switch on the right, RJ45 on the top, DRC16 cable out the
// bottom. The LiPo is no longer on the board - it hangs from the lid over the MCP23017 modules.
USB_X = 17.15;  USB_Z = 4.0;             // TP4056 USB-C on the LEFT wall: module taped flat (z above PCB top)
USB_OPEN = [13.0, 8.5];                  // fits a plug's overmold, with room for module and tape variation
SW1_X = 55.0;  SW1_Z = 2.0;              // OS102011MA1Q slide switch lever, right wall
SW1_OPEN = [7.0, 5.0];
U1_X = 105.11;                           // RP2350-ETH centre line; the RJ45 overhangs the top edge by 1.3 mm
HDR_H = 8.5;                             // female header height: module PCB bottom above carrier PCB top
RJ_W = 17.5; RJ_Z0 = HDR_H + 0.5; RJ_Z1 = HDR_H + 13.5;   // RJ45 opening (jack ~16 x 12, with margin)
MOD_W = 22.5;                            // slot for the module PCB edge
BUTTONS = [[56.75, 15.95], [68.75, 15.95], [80.75, 15.95]];   // UP NEXT START (switch body centres)
SW_H = 13.0;                             // tactile switch height incl. actuator
CHG_WIN = [4.0, 10.0, 27.0, 24.0];       // thin lid window over the TP4056 module's charge LEDs
CHG_WIN_T = 0.6;                         // remaining lid skin: light shows through in white/natural filament
LIPO = [8.0, 38.0, 42.0, 90.0];          // LiPo pocket in the LID, over the MCP23017 modules
LIPO_H = 11.0;                           // pouch (max 10 mm) + foam tape, hanging from the lid underside
LIPO_RIB = 5.0;                          // how far the locating ribs reach down from the lid
BUZZER = [37.8, 25.0];
J1_X = 58.8;                             // centre of the J1 wire-hole field

// LCD (Waveshare 1.9" module, 51.2 x 27.3, active area 42.72 x 22.70)
LCD_C = [70.5, 53.0];
LCD_M = [51.2, 27.3];
LCD_WIN = [43.7, 23.7];
LCD_WIN_OFS = [0, 0];                    // shift the window if the active area is off-centre on your module
LCD_T = 4.0;                             // module thickness (glass + PCB) at its long edges
LCD_POCKET = 1.0;                        // recess in the lid underside
LCD_BOSS_DY = 17.65;                     // retainer screw bosses above and below the module

// ---- helpers --------------------------------------------------------------------------------------
module rbox(l, d, h, r) {
    hull() for (x = [r, l - r], y = [r, d - r]) translate([x, y, 0]) cylinder(r = r, h = h);
}
// rounded opening through a wall that is normal to x (w along y, h along z)
module slot_x(xc, yc, zc, w, h, depth = 10, r = 1.2) {
    translate([xc, yc, zc]) rotate([0, 90, 0])
        hull() for (a = [-1, 1], b = [-1, 1])
            translate([a * (h / 2 - r), b * (w / 2 - r), -depth / 2]) cylinder(r = r, h = depth);
}
module label(s, x, y, size = 3.2, rot = 0) {
    translate([cx(x), cy(y), Z_WALL + LID_T - 0.6]) rotate(rot)
        linear_extrude(1) text(s, size = size, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");
}

// ---- openings shared by base and lid (the lid's locating lip must clear them too) -----------------
// rounded opening through a wall that is normal to y (w along x, h along z)
module slot_y(xc, yc, zc, w, h, depth = 10, r = 1.2) {
    translate([xc, yc, zc]) rotate([90, 0, 0])
        hull() for (a = [-1, 1], b = [-1, 1])
            translate([a * (w / 2 - r), b * (h / 2 - r), -depth / 2]) cylinder(r = r, h = depth);
}

module openings() {
    // left wall: TP4056 USB-C.  right wall: power switch lever
    slot_x(WALL / 2, cy(USB_X), Z_TOP + USB_Z, USB_OPEN[0], USB_OPEN[1], 12, 2.5);
    slot_x(L - WALL / 2, cy(SW1_X), Z_TOP + SW1_Z, SW1_OPEN[0], SW1_OPEN[1], 12, 1.0);
    // top wall: RJ45 of the RP2350-ETH, plus a slot for the module's PCB edge below it
    slot_y(cx(U1_X), D - WALL / 2, Z_TOP + (RJ_Z0 + RJ_Z1) / 2, RJ_W, RJ_Z1 - RJ_Z0, 12, 1.0);
    slot_y(cx(U1_X), D - WALL / 2, Z_TOP + HDR_H + 0.5, MOD_W, 2.6, 12, 0.5);
}

// cable exit in the bottom wall: a notch from the top of the wall down to just above the PCB
CAB_Z = Z_TOP + 3.0;                    // ribbon rests here (above the soldered wire ends)
RIB_W = 91.0;                           // 70-way ribbon, 1.27 mm pitch = 88.9 mm
RIB_GAP = 0.8;                          // clamp gap left by the lid tongue (ribbon ~1.0 mm thick)
ROUND_D = 13.0;                         // sleeved 64-wire bundle
module cable_notch() {
    if (cable == "ribbon")
        translate([cx(J1_X) - RIB_W / 2, -1, CAB_Z]) cube([RIB_W, WALL + 2, 50]);
    else
        translate([cx(J1_X), -1, CAB_Z + ROUND_D / 2]) rotate([-90, 0, 0]) hull() {
            cylinder(d = ROUND_D, h = WALL + 2);
            translate([-ROUND_D / 2, 0, 0]) cube([ROUND_D, 50, WALL + 2]);
        }
}

// ---- base ------------------------------------------------------------------------------------------
module base() {
    difference() {
        union() {
            difference() {
                rbox(L, D, Z_WALL, R_OUT);
                translate([WALL, WALL, FLOOR]) rbox(L - 2 * WALL, D - 2 * WALL, Z_WALL, 1);
            }
            for (h = HOLES) translate([cx(h[0]), cy(h[1]), 0]) cylinder(d = 7, h = Z_PCB);
            // extra supports under the button rows, so pressing a button does not flex the board
            for (p = [[72, 24], [62, 72]]) translate([cx(p[0]), cy(p[1]), 0]) cylinder(d = 5, h = Z_PCB);
        }
        for (h = HOLES) translate([cx(h[0]), cy(h[1]), -1]) {
            cylinder(d = 3.4, h = 20);
            cylinder(d = 6.5, h = 1 + 3);                       // M3 head counterbore
        }
        openings();
        cable_notch();
        // labels beside the wall openings
        translate([0.5, cy(USB_X), Z_TOP + USB_Z + 7.5]) rotate([90, 0, -90])
            linear_extrude(1) text("USB-C", size = 3, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");
        translate([L - 0.5, cy(SW1_X), Z_TOP + SW1_Z + 5.5]) rotate([90, 0, 90])
            linear_extrude(1) text("ON", size = 3, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");
        translate([cx(U1_X) - 14, D - 0.5, Z_TOP + RJ_Z1 + 3.0]) rotate([90, 0, 180])
            linear_extrude(1) text("ETH", size = 3, font = "Liberation Sans:style=Bold", halign = "center", valign = "center");
    }
}

// ---- lid ---------------------------------------------------------------------------------------------
LIP_H = 3.0; LIP_T = 1.2; LIP_CLR = 0.25;
GUIDE_LEN = 7.0;                         // plunger guide tube below the lid
GUIDE_ID = 8.6;

module lid() {
    difference() {
        union() {
            translate([0, 0, Z_WALL]) rbox(L, D, LID_T, R_OUT);
            // locating lip inside the walls
            translate([0, 0, Z_WALL - LIP_H]) difference() {
                translate([WALL + LIP_CLR, WALL + LIP_CLR, 0])
                    rbox(L - 2 * (WALL + LIP_CLR), D - 2 * (WALL + LIP_CLR), LIP_H + 0.1, 1);
                translate([WALL + LIP_CLR + LIP_T, WALL + LIP_CLR + LIP_T, -1])
                    rbox(L - 2 * (WALL + LIP_CLR + LIP_T), D - 2 * (WALL + LIP_CLR + LIP_T), LIP_H + 2, 1);
            }
            // posts that clamp the PCB onto the base standoffs
            for (h = HOLES) translate([cx(h[0]), cy(h[1]), Z_TOP]) cylinder(d = 7, h = INNER_H + 0.1);
            // plunger guides
            for (b = BUTTONS) translate([cx(b[0]), cy(b[1]), Z_WALL - GUIDE_LEN]) cylinder(d = GUIDE_ID + 3, h = GUIDE_LEN + 0.1);
            // LiPo pocket on the lid underside: four ribs the taped-on pouch drops into
            for (y = [LIPO[1], LIPO[3]]) translate([cx(LIPO[0]), cy(y) - 0.9, Z_WALL - LIPO_RIB])
                cube([LIPO[2] - LIPO[0], 1.8, LIPO_RIB + 0.1]);
            for (x = [LIPO[0], LIPO[2]]) translate([cx(x) - 0.9, cy(LIPO[3]), Z_WALL - LIPO_RIB])
                cube([1.8, LIPO[3] - LIPO[1], LIPO_RIB + 0.1]);
            // LCD locating rim and retainer bosses
            translate([cx(LCD_C[0]), cy(LCD_C[1]), Z_WALL - 2]) difference() {
                translate([-(LCD_M[0] / 2 + 1.5), -(LCD_M[1] / 2 + 1.5), 0]) cube([LCD_M[0] + 3, LCD_M[1] + 3, 2.1]);
                translate([-(LCD_M[0] / 2 + 0.3), -(LCD_M[1] / 2 + 0.3), -1]) cube([LCD_M[0] + 0.6, LCD_M[1] + 0.6, 5]);
            }
            for (s = [-1, 1]) translate([cx(LCD_C[0]), cy(LCD_C[1]) + s * LCD_BOSS_DY, Z_WALL - (LCD_T - LCD_POCKET) + 0.3])
                cylinder(d = 6, h = LCD_T);
            // cable clamp tongue: fills the notch in the base's bottom wall down to the cable
            if (cable == "ribbon")
                translate([cx(J1_X) - RIB_W / 2 + 0.2, 0, CAB_Z + RIB_GAP])
                    difference() {
                        cube([RIB_W - 0.4, WALL, Z_WALL - CAB_Z - RIB_GAP + 0.1]);
                        // two grooves leave clamping ridges along the bottom edge
                        for (yy = [0.5, 1.6]) translate([-1, yy, -0.01]) cube([RIB_W + 2, 0.3, 0.4]);
                    }
            else
                translate([cx(J1_X) - ROUND_D / 2 + 0.2, 0, CAB_Z + ROUND_D / 2])
                    difference() {
                        cube([ROUND_D - 0.4, WALL, Z_WALL - CAB_Z - ROUND_D / 2 + 0.1]);
                        translate([ROUND_D / 2 - 0.2, -1, 0]) rotate([-90, 0, 0]) cylinder(d = ROUND_D - 1.0, h = WALL + 2);
                    }
        }
        // heat-set insert holes in the posts
        for (h = HOLES) translate([cx(h[0]), cy(h[1]), Z_TOP - 1]) cylinder(d = 4.0, h = 1 + 7);
        // button holes
        for (b = BUTTONS) translate([cx(b[0]), cy(b[1]), Z_WALL - GUIDE_LEN - 1]) cylinder(d = GUIDE_ID, h = 30);
        // charge-LED window: thin skin over the TP4056 module
        translate([cx(CHG_WIN[0]), cy(CHG_WIN[3]), Z_WALL - 1]) cube([CHG_WIN[2] - CHG_WIN[0], CHG_WIN[3] - CHG_WIN[1], 1 + LID_T - CHG_WIN_T]);
        // LCD: pocket in the underside and a bevelled window
        translate([cx(LCD_C[0]) - (LCD_M[0] + 0.6) / 2, cy(LCD_C[1]) - (LCD_M[1] + 0.6) / 2, Z_WALL - 1])
            cube([LCD_M[0] + 0.6, LCD_M[1] + 0.6, 1 + LCD_POCKET]);
        translate([cx(LCD_C[0] + LCD_WIN_OFS[0]), cy(LCD_C[1] + LCD_WIN_OFS[1]), Z_WALL]) hull() {
            translate([-LCD_WIN[0] / 2, -LCD_WIN[1] / 2, -0.5]) cube([LCD_WIN[0], LCD_WIN[1], 0.5 + LCD_POCKET + 0.01]);
            translate([-LCD_WIN[0] / 2 - 1.5, -LCD_WIN[1] / 2 - 1.5, LID_T + 0.01]) cube([LCD_WIN[0] + 3, LCD_WIN[1] + 3, 0.01]);
        }
        for (s = [-1, 1]) translate([cx(LCD_C[0]), cy(LCD_C[1]) + s * LCD_BOSS_DY, Z_WALL - 10]) cylinder(d = 2.2, h = 10 + LID_T - 0.8);
        // buzzer sound holes
        for (a = [0 : 60 : 359]) translate([cx(BUZZER[0]) + 4 * cos(a), cy(BUZZER[1]) + 4 * sin(a), 0]) cylinder(d = 1.8, h = 60);
        translate([cx(BUZZER[0]), cy(BUZZER[1]), 0]) cylinder(d = 1.8, h = 60);
        // the lip and tongue must clear the wall openings
        openings();
        // engraved labels
        label("UP", 56.75, 24.0, 2.6); label("NEXT", 68.75, 24.0, 2.6); label("START", 80.75, 24.0, 2.6);
        label("CHARGE", 15.5, 29.0, 2.6);
        label("RELAYBOX TESTER", 66.0, 76.0, 4.5);
        label("DRC16-70S CABLE TO RELAYBOX", J1_X, 98.5, 3);
    }
}

// ---- button plunger (shown in its resting position on the switch) -----------------------------------
STEM_D = 4.0; STEM_H = 1.2; FLANGE_D = 11.0; FLANGE_H = 1.0; CONE_H = 1.5;
KNOB_D = GUIDE_ID - 0.5; KNOB_OUT = 1.5;   // knob protrudes 1.5 mm above the lid
module button() {
    knob_z0 = STEM_H + FLANGE_H + CONE_H;
    knob_h = (INNER_H + LID_T + KNOB_OUT) - SW_H - knob_z0;
    cylinder(d = STEM_D, h = STEM_H + 0.01);
    translate([0, 0, STEM_H]) cylinder(d = FLANGE_D, h = FLANGE_H + 0.01);
    translate([0, 0, STEM_H + FLANGE_H]) cylinder(d1 = FLANGE_D, d2 = KNOB_D, h = CONE_H + 0.01);
    translate([0, 0, knob_z0]) hull() {
        cylinder(d = KNOB_D, h = knob_h - 0.8);
        cylinder(d = KNOB_D - 1.6, h = knob_h);             // rounded-off top edge
    }
}

// ---- LCD retainer bar --------------------------------------------------------------------------------
module retainer() {
    w = 14; len = 2 * LCD_BOSS_DY + 8; t = 3;
    difference() {
        translate([-w / 2, -len / 2, 0]) cube([w, len, t]);
        for (s = [-1, 1]) translate([0, s * LCD_BOSS_DY, -1]) cylinder(d = 2.8, h = t + 2);
        // relief over the middle of the module's back (parts and connector); it presses only near the edges
        translate([-w / 2 - 1, -11, t - 1.5]) cube([w + 2, 22, 2]);
    }
}

// ---- output -------------------------------------------------------------------------------------------
if (part == "base") base();
if (part == "lid") translate([0, D, Z_WALL + LID_T]) rotate([180, 0, 0]) lid();     // printed top face down
if (part == "button") button();
if (part == "retainer") retainer();
if (part == "assembly") {
    color("SlateGray") base();
    color("DarkGreen") translate([cx(0), cy(BH), Z_PCB]) cube([BW, BH, PCB_T]);
    color("Gainsboro", 0.55) lid();
    for (b = BUTTONS) color("OrangeRed") translate([cx(b[0]), cy(b[1]), Z_TOP + SW_H]) button();
    color("DimGray") translate([cx(LCD_C[0]), cy(LCD_C[1]), Z_WALL - (LCD_T - LCD_POCKET) + 0.3 - 3]) retainer();
}
