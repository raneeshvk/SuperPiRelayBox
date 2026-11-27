# RelayBox Tester case

A two-part 3D-printed case for the tester carrier PCB, Rev D ([../pcb](../pcb)). Outside size: 129.8 × 107.8 × 35.1 mm.

![assembly](images/assembly.png)

| Side | What's there |
|---|---|
| Lid | LCD window, UP / NEXT / START buttons, buzzer holes, a thin window over the TP4056 charge LEDs, and a ribbed pocket that holds the LiPo |
| Left wall | USB-C of the TP4056 charger module (the opening fits a plug's overmold) |
| Right wall | Power slide switch lever |
| Top wall | RJ45 of the RP2350-ETH |
| Bottom wall | Exit for the DRC16-70S cable. The lid clamps it when closed (strain relief). |

The DRC16-70S connector stays on its flying lead and is not mounted on the case. It is screwed to the
RelayBox before a test.

## The battery hangs from the lid

The LiPo is **not** on the board in Rev D. It is taped into a ribbed pocket on the lid underside,
directly above the two MCP23017 modules, which are only 10 mm tall. A 10 mm pouch plus tape leaves
about 4 mm of clearance. Moving it off the board is what let the PCB shrink from 140 × 118 to
124 × 102 mm.

The pouch's leads go to the TP4056's B+/B− pads, so the lid is tethered by two wires. Use about
80 mm of slack, or fit a JST-PH pigtail so the lid can be lifted off completely.

## Flashing the firmware

Remove the four screws and lift the lid (the LiPo leads tether it, so lay it beside the base). The
RP2350-ETH's USB-C faces into the board, and Rev D keeps a 13.5 × 23 mm zone in front of it
completely empty of parts, so an ordinary USB-C plug goes straight in. Setting the RelayBox IP needs
no opening at all: that is done with the buttons.

## Files

| File | Print | Notes |
|---|---|---|
| `stl/base.stl` | 1 | Prints upright as it is |
| `stl/lid.stl` | 1 | Already turned top face down. Its posts, ribs and clamp tongue point up, so it needs no supports. |
| `stl/button.stl` | 3 | Prints knob down as it is. The 45° cone under the flange needs no supports. |
| `stl/retainer.stl` | 1 | Clamp bar for the LCD |
| `relaybox_tester_case.scad` | | OpenSCAD source. Every position comes from the PCB file. |
| `export_stl.sh` | | Regenerates the STLs and images. Run `./export_stl.sh round` for a sleeved-bundle cable instead of flat ribbon. |

Print the lid in white or natural filament so the charge LEDs show through its 0.6 mm window. Use PETG or
PLA with 0.2 mm layers, 3 walls and 20 % infill. The base is 129.8 × 107.8 mm, which fits
any 150 mm or larger bed.

## Hardware

| Qty | Part |
|---|---|
| 4 | M3 × 12 screws (socket or pan head) |
| 4 | M3 heat-set inserts, 4.0 mm hole, up to 5.7 mm long |
| 2 | M2.5 × 6 self-tapping screws (LCD retainer) |
| 4 | Stick-on rubber feet (optional) |
| — | Double-sided foam tape (LiPo, TP4056 module) |

## Assembly

1. Press the four heat-set inserts into the bottoms of the lid's corner posts with a soldering iron.
2. Drop the three button plungers into their guide tubes from the inside of the lid, knob first.
3. Lay the LCD module face down in its pocket in the lid, with the display area in the window. Screw the
   retainer bar over its back with the 2 M2.5 screws. The bar's recessed side faces the module, so it
   presses only near the long edges.
4. Tape the LiPo into the ribbed pocket beside it, leads pointing toward the right-hand end.
5. Solder the DRC16-70S cable to J1 (see [../pcb/README.md](../pcb/README.md)). Lay the PCB on the base
   standoffs, with the cable lying flat in the notch of the bottom wall.
6. Check that the TP4056 module's USB-C lines up with the left-wall opening. Connect the LCD cable to J2
   and the LiPo leads to the TP4056's B+/B−, then lower the lid. Hold the base upside down and
   drive the four M3 screws through the base and the PCB into the inserts. The lid's posts press the PCB
   onto the standoffs, and the tongue clamps the cable.

## Things to check before printing

Some parts were not measured; their values come from datasheets and are parameters at the top of the
`.scad` file:

- **RJ45 opening** (`HDR_H`, `RJ_Z0`, `RJ_Z1`): this assumes the module sits on 8.5 mm female headers.
  If you solder it directly to the board, set `HDR_H = 0`.
- **LCD window** (`LCD_WIN_OFS`): the window is centred on the module. If your module's active area is
  off-centre, shift the window with this offset. The module's thickness is `LCD_T` = 4.0 mm.
- **USB-C height** (`USB_Z`): the opening assumes the TP4056 module lies flat on 1 mm foam tape, with its
  socket centre about 4 mm above the PCB. The opening is 8.5 mm tall, so it tolerates some variation.
- **LiPo pocket** (`LIPO`, `LIPO_H`, `LIPO_RIB`): sized for a 34 × 52 × 10 mm pouch (e.g. 103450). A
  thicker pouch will foul the MCP23017 modules; check the clearance before closing the lid.

Print a test piece first if you're unsure: the lid alone shows whether the posts, buttons, LCD pocket
and LiPo pocket line up with the board.
