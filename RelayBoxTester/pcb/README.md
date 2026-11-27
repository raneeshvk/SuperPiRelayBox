# RelayBox Tester carrier PCB (Rev A)

A 2-layer 140 × 118 mm carrier board for the tester. The Waveshare RP2350-ETH is the only plug-in module.
Everything else is on the board: the two MCP23017 input expanders, the IP5306 charger/boost and the
18650 holder. The firmware is the same as for the hand-wired build ([../firmware](../firmware)), with no pin changes.

![top](images/pcb_top_3d.png)

## Files

| File | What it is |
|---|---|
| `RelayBoxTesterPCB.kicad_pro/.kicad_sch/.kicad_pcb` | KiCad 10 project: schematic (2 sheets) and routed board |
| `inputs.kicad_sch` | Sheet 2: the two MCP23017s, the 1k input arrays and J1 |
| `Tester.kicad_sym`, `Tester.pretty/` | Project symbols and footprints (RP2350-ETH socket, DRC16 wire pads) |
| `generate_pcb_schematic.py` | Writes the schematic, the symbols and footprints, and the net classes |
| `build_pcb.py`, `add_zones.py`, `run_pcb.sh` | Placement, GND zones, Freerouting autoroute, clean-up and DRC |
| `fix_routes.py` | Hand-finishes the few connections Freerouting left on this routing |
| `images/` | 3D renders and a copper/silkscreen SVG |

Check status: ERC has 0 errors. DRC has 0 errors, 0 unconnected items and 0 schematic-parity issues. Seven
"starved thermal" warnings remain. Each of those pads is still connected: by a track, by its single
thermal spoke, or through its plated hole to the bottom GND plane.

## Ordering

- **2 layers, 1.6 mm, 2 oz (70 µm) copper.** The charger tracks (VBUS, VBAT, inductor, VOUT, +5V) are
  0.6 mm wide. At 2 oz they carry the IP5306's 2 A charge and 2.1 A boost current with little temperature
  rise; at 1 oz they would run warm.
- Minimums used: 0.2 mm clearance, 0.25 mm track, 0.6/0.3 mm vias (0.45 mm minimum). Any standard
  process can make it.
- Minimum drill is 0.3 mm. The IP5306 thermal vias were enlarged from the library's 0.2 mm, so the board
  is within JLCPCB's standard 2-layer process. DRC therefore reports that U4 differs from its library
  footprint; that warning is expected.

### JLCPCB

Run `./make_jlcpcb.sh` to regenerate everything in `jlcpcb/`.

| File | Use |
|---|---|
| `jlcpcb/RelayBoxTesterPCB_gerbers.zip` | Upload this for the PCB: Gerbers plus Excellon drill files (mm, plated and non-plated holes separate) |
| `jlcpcb/bom_jlcpcb.csv`, `jlcpcb/cpl_jlcpcb.csv` | Only for JLCPCB SMT assembly: the 42 SMD parts. Through-hole parts are left for hand soldering. |

Order settings: 2 layers, 140 × 118 mm, 1.6 mm FR-4, **2 oz outer copper**, HASL or ENIG, any mask colour.
The other defaults are fine.

For SMT assembly, the BOM has no LCSC part numbers yet. Pick each part in JLCPCB's part matcher by
value and footprint. Then check the placement preview: the rotations of J3, SW1, U4 and the diodes
often need correcting, because JLCPCB's part models use different zero orientations from KiCad's.

## Bill of materials

All SMD parts are 0805 or larger, except the 0603 resistor arrays and the SOIC chips, so the board
can be soldered by hand.

| Ref | Qty | Value | Footprint |
|---|---|---|---|
| U1 | 1 | Waveshare RP2350-ETH, on 2× 1×12 female headers | RP2350-ETH_Socket |
| U2 | 1 | MCP23017-E/SO, address 0x27 | SOIC-28W |
| U3 | 1 | MCP23017-E/SO, address 0x26 | SOIC-28W |
| U4 | 1 | IP5306 (charger + 5 V boost) | SOIC-8 with exposed pad |
| L1 | 1 | 1 µH, Isat > 4.5 A | 7.3 × 7.3 mm |
| RN1–RN8 | 8 | 4× 1k convex array | 4×0603 |
| R1, R2 | 2 | 100k | 0805 |
| R3 | 1 | 1k | 0805 |
| R4, R7, R8, R11 | 4 | 10k | 0805 |
| R5, R6 | 2 | 4.7k (I²C pull-ups) | 0805 |
| R10, R12 | 2 | 2 Ω (IP5306 input/battery snubbers) | 0805 |
| R13, R14 | 2 | 5.1k (USB-C CC pull-downs) | 0805 |
| C1, C2, C3 | 3 | 100 nF | 0805 |
| C10–C13 | 4 | 10 µF 10 V X5R | 0805 |
| C14–C16 | 3 | 22 µF 10 V X5R | 0805 |
| D1 | 1 | SS14 Schottky | SMA |
| D2 | 1 | 1N4148W | SOD-123 |
| D3 | 1 | Red LED (charging) | 0805 |
| D4 | 1 | Green LED (battery) | 0805 |
| Q1 | 1 | MMBT3904 | SOT-23 |
| BZ1 | 1 | Active buzzer, 5 V, 12 mm | THT, 7.6 mm pitch |
| BT1 | 1 | Keystone 1042 18650 holder + one protected 18650 cell | THT |
| J1 | — | 64 wire holes for the DRC16-70S cable | 1.0 mm holes |
| J2 | 1 | 1×8 pin header for the 1.9" LCD | 2.54 mm |
| J3 | 1 | USB-C receptacle, HRO TYPE-C-31-M-12 (power only) | SMD + shell |
| SW1 | 1 | Slide switch, C&K PCM12 (power) | SMD |
| SW2–SW5 | 4 | 6 × 6 mm tactile switch, **13 mm tall** (UP, NEXT, START, PWR KEY) | THT |
| H1–H4 | 4 | M3 mounting holes | — |

## Assembly

1. Solder the IP5306 first. Its exposed pad is the GND and heat path, and the footprint has thermal vias,
   so it can be soldered from the bottom: tin the pad through the vias with a hot iron, or use hot air.
2. Fit the other SMD parts, then the USB-C socket. Solder its shell tabs well: they hold the socket when a
   cable is pulled.
3. Fit the tall parts: the tactile switches, the buzzer, the 18650 holder and the two 1×12 female headers
   for the RP2350-ETH. The module's RJ45 overhangs the right board edge by 1 mm, so it sits flush with the
   case's side wall.
4. Before fitting the module and the cell, power the board from USB-C and switch it on. +5V should read
   about 5 V and VSYS about 4.7 V (after D1), and +3V3 should read 0 V (it comes from the module). Then fit the module and the cell.
5. Wire the LCD to J2 with the 8-wire cable that comes with the Waveshare module. The J2 pin order matches
   the cable, and the LCD sits in the lid window.

### J1: the DRC16-70S cable

The DRC16-70S connector is screwed to the RelayBox before a test, so it is on a flying lead and is not
fixed to the case. Solder the 64 wires straight into J1's holes. Each hole is labelled with the DRC16 pin
number it takes. The holes are grouped by relay, in the order R9–R16, R1–R8, R25–R32, R17–R24 (the same
order as the 1k arrays above them). Each group has a top row of NO pins and a bottom row of COM pins. The
six unused DRC16 pins (7, 8, 21, 22, 35, 36) have their own holes at the right end, marked n/c, so every
wire has a home.

Use about 0.5 m of 70-way flat cable, or 64 wires of 26–28 AWG in a braided sleeve. Pass the cable through
the strain-relief slot in the case bottom wall before you solder it. Then check each circuit with a meter
from the DRC16 pin to the pad on the matching array, as in the wiring table in [../README.md](../README.md).

## Regenerating the board

```
./run_pcb.sh /path/to/freerouting-2.1.0.jar    # schematic, ERC, placement, zones, autoroute, DRC
python3 fix_routes.py RelayBoxTesterPCB.kicad_pcb
kicad-cli pcb drc --refill-zones --save-board RelayBoxTesterPCB.kicad_pcb
```

`run_pcb.sh` needs KiCad 10 (Flatpak) and Freerouting 2.1 on Java 21 (pass the jar's path as the argument).
Freerouting gives a different result on every run. `fix_routes.py` matches only the routing in this
repository: after a fresh autoroute it stops without changing anything, and the few remaining connections
must be finished by hand in KiCad. Edits made by hand in KiCad are lost when the scripts run again.
