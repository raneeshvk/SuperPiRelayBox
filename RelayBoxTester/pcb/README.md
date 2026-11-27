# RelayBox Tester carrier PCB (Rev D)

A **two-layer** 124 × 102 mm carrier board, made by JLCPCB: plated holes, solder mask, ground pour on
both layers, **through-hole parts only**, and no jumpers or wire links. The active circuits are plug-in
modules:

- **Waveshare RP2350-ETH** on 2× 1×12 sockets, standing on end with its RJ45 over the top board edge.
- **2× Waveshare MCP23017 IO Expansion Boards**, plugged in upside down. U2 is 0x27 and U3 is 0x26.
- **TP4056 USB-C charger module** with battery protection, taped to the board at the top left with its
  USB-C facing the left wall, wired to J3.
- **1-cell 3.7 V LiPo**, taped into a pocket on the **case lid** (not on the board), over the modules.

The relay NO lines go straight from the DRC16 wire holes to the MCP23017 inputs; the firmware turns on
the inputs' internal pull-ups.

![top](images/pcb_top_3d.png)

## What changed from Rev C

| | Rev C | Rev D |
|---|---|---|
| Copper | single-sided, for CNC milling | **two layers, made by JLCPCB** |
| Wire links / jumpers | 9 | **none** |
| Board size | 140 × 118 mm | **124 × 102 mm** (23 % less area) |
| LiPo | 34 × 52 mm bay on the board | in a pocket on the lid, over the modules |
| Power switch | lever pointed into the board | **lever points out of the right edge** |
| Buttons | stepped diagonally | **straight row**, 12 mm apart |
| RP2350-ETH USB-C | blocked by parts | **empty FLASH zone** in front of it (lid off to flash) |
| Charger USB-C | right wall | left wall |
| LCD header J2 | horizontal | vertical beside U1, pin order DIN CLK GND CS DC RST BL VCC |
| Resistors | 1/4 W vertical | **1/8 W** vertical (smaller column beside FLASH) |

The GPIO assignment is **unchanged** from Rev C, so the firmware needs no edits.

## State of the board

| Check | Result |
|---|---|
| ERC | 0 errors, 0 warnings |
| Schematic ↔ board parity | 0 issues |
| DRC | **0 violations** (clearance, width, drill, annular ring, edge, silkscreen, mask) |
| Unrouted connections | **0** |

## FLASH: reaching the RP2350-ETH's USB-C

The RP2350-ETH's own USB-C (used to flash firmware) faces into the board. The silkscreen box marked
**FLASH — keep clear**, directly in front of it, is 13.5 × 23 mm with **no components in it at all**,
so with the lid off an ordinary USB-C plug goes straight in. Tracks run under the zone on the bottom
copper, which is fine.

## Ordering from JLCPCB

`jlcpcb/RelayBoxTesterPCB_gerbers.zip` (made by `./make_jlcpcb.sh`) is the upload. On jlcpcb.com choose:

| Option | Value |
|---|---|
| Layers | 2 |
| Dimensions | 124 × 102 mm (read from the outline) |
| Thickness | 1.6 mm |
| Surface finish | HASL (with lead) or lead-free HASL |
| Everything else | defaults |

The design stays inside JLCPCB's standard process (0.3 mm tracks, 0.2 mm gaps, 0.7 / 0.35 mm vias, smallest
hole 0.7 mm), so there is no extra charge. `jlcpcb/bom.csv` lists the parts; every one is through-hole and
soldered by hand, so no assembly files are needed.

## Bill of materials

| Ref | Qty | Part |
|---|---|---|
| U1 | 1 | Waveshare RP2350-ETH, on 2× 1×12 female headers (8.5 mm) |
| U2, U3 | 2 | Waveshare MCP23017 IO Expansion Board, each on 2× 1×10 + 1× 1×6 female headers (8.5 mm) |
| U4 | 1 | LM4040-2.0 (2.048 V shunt reference, TO-92), e.g. LM4040C20ILP |
| — | 2 | 1×6 straight male headers, one per MCP23017 module (see Assembly) |
| — | 1 | TP4056 USB-C charger module **with protection** (DW01 + 8205A, pads IN+ IN− B+ B− OUT+ OUT−) |
| — | 1 | 1-cell 3.7 V LiPo pouch, up to 34 × 52 × 10 mm (e.g. 103450, 2000 mAh), taped into the lid |
| J1 | — | 64 wire holes for the DRC16-70S cable |
| J2 | 1 | 1×8 male header for the LCD cable |
| J3 | 1 | 1×2 header for the TP4056 OUT+ / OUT− wires |
| SW1 | 1 | Right-angle slide switch, C&K OS102011MA1Q (power) |
| SW2–SW4 | 3 | 6 × 6 mm tactile switch, **13 mm tall** (UP, NEXT, START) |
| D1 | 1 | 1N5817 Schottky |
| D2 | 1 | 1N4148 |
| Q1 | 1 | 2N3904 |
| BZ1 | 1 | Active buzzer, **3–5 V**, 12 mm, 7.6 mm pin spacing |
| R1, R2 | 2 | 100k, **1/8 W** axial (DIN0204), **mounted vertically** |
| R3 | 1 | 1k, 1/8 W, vertical |
| R4 | 1 | 10k, 1/8 W, vertical |
| R5, R6, R7 | 3 | 4.7k, 1/8 W, vertical |
| C1 | 1 | 100 nF ceramic disc, 2.5 mm pitch |
| C2 | 1 | 47 µF 10 V electrolytic, 6.3 mm, 2.5 mm pitch |
| — | 1 | Waveshare 1.9 inch LCD Module (ST7789V2, 170 × 320) with its 8-wire cable |

All seven resistors stand on end: bend one lead back along the body so both leads are 2.54 mm apart.

## How the power works

```
USB-C ─► TP4056 module ─► LiPo (B+/B−)
              │ OUT+/OUT− (protected battery)
              ▼
             J3 ─► SW1 POWER ─► D1 1N5817 ─► VSYS ─► RP2350-ETH (ME6217 LDO → 3.3 V)
                                          └─► buzzer
```

- Charging runs on the TP4056 module and its own LEDs show the state. The tester can stay on while it charges.
- The RP2350-ETH makes 3.3 V from VSYS with its own LDO, so it runs from 4.2 V down to about 3.4 V.
  Below roughly 3.7 V the 3.3 V rail starts to sag with the battery.
- D1 keeps the RP2350-ETH's own USB port (used for flashing) from back-feeding 5 V into the LiPo.
- That sagging rail is also the ADC's reference, so without a correction a falling battery would read as
  rising. U4 (2.048 V on GP28/ADC2) lets the firmware measure the real rail
  (`PIN_VREF_ADC` in `firmware/src/pins.h`) and correct the reading.
- The 3.3 V rail powers both MCP23017 modules and the LCD.

## Pin assignment

The GPIO numbers changed in Rev C (and stay the same in Rev D) so that every signal leaves the module on the row facing into
the board, so the signals fan out without crossings. `firmware/src/pins.h` matches.

| GPIO | Use | | GPIO | Use |
|---|---|---|---|---|
| GP0 | LCD DC | | GP7 | **button UP** |
| GP1 | LCD CS | | GP8 | **button NEXT** |
| GP2 | LCD SCK | | GP9 | **button START** |
| GP3 | LCD MOSI | | GP22 | **LCD backlight** |
| GP4 | I²C SDA | | GP26 | battery sense |
| GP5 | I²C SCL | | GP27 | buzzer |
| GP6 | LCD RST | | GP28 | 2.048 V reference |

## Assembly

1. Solder the low parts first: the seven vertical resistors, D1, D2, C1, Q1, U4, then C2, the buzzer and SW1.
   SW1's lever points out of the right board edge.
2. Solder the sockets: 2× 1×12 for the RP2350-ETH, and for each MCP23017 module 2× 1×10 plus 1× 1×6. The
   outlines are on the silkscreen (PB, PA, I2C).
3. On each **MCP23017 module**:
   - Solder a 1×6 straight male header into the six I²C pads (VCC, GND, SDA, SCL, INTA, INTB; square
     pad = VCC), on the same side as the module's existing IO pins.
   - Set the address: U2 (left) leaves A0, A1 and A2 open (0x27); on U3 (right) bridge A0 (0x26).
   - Plug it in **upside down** — components and PH2.0 socket facing the carrier, pins into the sockets,
     the PB header into the strip marked PB.
4. Solder J2 (LCD, vertical, beside U1: plug the LCD cable per the DIN…VCC labels next to it) and the
   three 13 mm buttons.
5. Wire the **TP4056 module**: tape it in its outlined bay at the top left with the USB-C facing the left
   edge. Run two wires from OUT+/OUT− across to J3 beside the power switch (square pad is +), about
   110 mm. The LiPo goes in the lid's pocket; its leads go to B+/B− with about 80 mm of slack so the
   lid can be lifted (or fit a JST-PH pigtail).
6. Before plugging the modules in, switch on and check: VSYS (U1 pin 2) ≈ battery − 0.3 V, and the 3.3 V
   pin at 0 V. Then fit the modules.

### J1: the DRC16-70S cable

The DRC16-70S is screwed to the RelayBox before a test, so it stays on a flying lead and is not fixed to
the case. Solder the 64 wires straight into J1's holes; each hole is labelled with the DRC16 pin it takes.

- **Grouping**: by relay, in the order R16–R9, R8–R1, R32–R25, R24–R17 — each group sits under the module
  header that reads it. NO pins are in the top row, COM pins in the bottom row.
- **Unused**: DRC16 pins 7, 8, 21, 22, 35 and 36 have holes at the right end, marked n/c.
- **Cable**: about 0.5 m of 70-way flat cable, or 64 wires of 26–28 AWG in a sleeve. Pass it through the
  case's cable slot before soldering.
- **Check**: meter each circuit against the wiring table in [../README.md](../README.md).

## Regenerating the board

```
./run_pcb.sh /path/to/freerouting-2.1.0.jar      # schematic, ERC, place, route, GND pour, DRC
./make_jlcpcb.sh                                 # Gerbers, drill files, BOM
```

`run_pcb.sh` needs KiCad 10 (Flatpak) and Freerouting 2.1 on Java 21. `add_zones.py` adds the edge
keep-outs before routing and the GND pour on both layers after it; `dsn_margin.py` adds a 10 µm clearance
margin so Freerouting's rounding never trips KiCad's DRC. Freerouting gives a different result every run,
so the tracks will differ after a rebuild. Edits made by hand in KiCad are lost when the scripts run again.
