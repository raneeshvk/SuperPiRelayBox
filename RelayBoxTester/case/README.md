# RelayBox Tester case

A two-part 3D-printed case for the tester carrier PCB ([../pcb](../pcb)). Outside size: 145.8 × 123.8 × 35.1 mm.

![assembly](images/assembly.png)

| Side | What's there |
|---|---|
| Lid | LCD window, UP / NEXT / START and PWR KEY buttons, CHG and BAT light pipes, buzzer holes |
| Left wall | USB-C charging socket (the opening fits a plug's overmold), power slide switch |
| Right wall | RJ45 of the RP2350-ETH |
| Front wall | Exit for the DRC16-70S cable. The lid clamps it when closed (strain relief). |

The DRC16-70S connector stays on its flying lead and is not mounted on the case. It is screwed to the
RelayBox before a test.

## Files

| File | Print | Notes |
|---|---|---|
| `stl/base.stl` | 1 | Prints upright as it is |
| `stl/lid.stl` | 1 | Already turned top face down. Its posts and clamp tongue point up, so it needs no supports. |
| `stl/button.stl` | 4 | Prints knob down as it is. The 45° cone under the flange needs no supports. |
| `stl/retainer.stl` | 1 | Clamp bar for the LCD |
| `relaybox_tester_case.scad` | | OpenSCAD source. Every position comes from the PCB file. |
| `export_stl.sh` | | Regenerates the STLs and images. Run `./export_stl.sh round` for a sleeved-bundle cable instead of flat ribbon. |

Print in PETG or PLA with 0.2 mm layers, 3 walls and 20 % infill. The base is 145.8 × 123.8 mm, which fits
any 150 mm or larger bed.

## Hardware

| Qty | Part |
|---|---|
| 4 | M3 × 12 screws (socket or pan head) |
| 4 | M3 heat-set inserts, 4.0 mm hole, up to 5.7 mm long |
| 2 | M2.5 × 6 self-tapping screws (LCD retainer) |
| 1 | 3 mm clear acrylic rod, about 50 mm (two light pipes, 24.5 mm each) |
| 4 | Stick-on rubber feet (optional) |

## Assembly

1. Press the four heat-set inserts into the bottoms of the lid's corner posts with a soldering iron.
2. Cut two 24.5 mm pieces of 3 mm clear rod. Push them through the CHG and BAT holes from the top until
   they are flush with the lid.
3. Drop the four button plungers into their guide tubes from the inside of the lid, knob first.
4. Lay the LCD module face down in its pocket in the lid, with the display area in the window. Screw the
   retainer bar over its back with the 2 M2.5 screws. The bar's recessed side faces the module, so it
   presses only near the long edges. Plug the LCD cable in.
5. Solder the DRC16-70S cable to J1 (see [../pcb/README.md](../pcb/README.md)). Lay the PCB on the base
   standoffs, with the cable lying flat in the notch of the front wall.
6. Connect the LCD cable to J2, fit a charged 18650 cell, and lower the lid. Hold the base upside down and
   drive the four M3 screws through the base and the PCB into the inserts. The lid's posts press the PCB
   onto the standoffs, and the tongue clamps the cable.

The RP2350-ETH's own USB-C port, used to flash firmware, faces into the case. To reach it, remove the four
screws and lift the lid. Setting the RelayBox IP needs no opening: it is done with the buttons.

## Things to check before printing

Some parts were not measured; their values come from datasheets and are parameters at the top of the
`.scad` file:

- **RJ45 opening** (`HDR_H`, `RJ_Z0`, `RJ_Z1`): this assumes the module sits on 8.5 mm female headers.
  If you solder it directly to the board, set `HDR_H = 0`.
- **LCD window** (`LCD_WIN_OFS`): the window is centred on the module. If your module's active area is
  off-centre, shift the window with this offset. The module's thickness is `LCD_T` = 4.0 mm.
- **Battery clearance:** the lid underside is 24 mm above the PCB. A cell in a Keystone 1042 holder stands
  about 20.5 mm.

Print a test piece first if you're unsure: the lid alone shows whether the posts, buttons, LED tubes and
LCD pocket line up with the board.
