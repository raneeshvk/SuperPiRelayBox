# RelayBox Tester

A battery-powered tester that plugs into the RelayBox's relay-output connector and Ethernet port. It
commands each of the 32 relays over UDP and checks that exactly the right COM–NO circuit closes. Results
show on a 1.9" LCD, with a buzzer for pass/fail.

```
 RelayBox                                   Tester
 ┌───────────────┐   Ethernet cable    ┌────────────────────────────┐
 │ W5100S-EVB-   │◄───────────────────►│ RP2350-ETH (CH9120)        │
 │ Pico  :8888   │   UDP XX0/XX1/XX2   │                            │
 │               │                     │ 2x MCP23017 (32 inputs)    │
 │ J2 DRC16-70P  │◄═══ mates with ════►│ J1 DRC16-70S               │
 │ R1..R32       │  64 pins: COM + NO  │ COM pins → GND             │
 │ COM/NO        │                     │ NO pins  → 1k → MCP input  │
 └───────────────┘                     └────────────────────────────┘
```

- `hardware/`: KiCad schematic (2 sheets) and [RelayBoxTester_Schematic.pdf](hardware/RelayBoxTester_Schematic.pdf).
  `generate_tester.py` regenerates it.
- `firmware/`: PlatformIO project for the RP2350-ETH (Arduino, earlephilhower core).

## How the test works

All 32 COM pins are tied to the tester's GND. Each NO pin goes to an MCP23017 input with its pull-up on
(through a 1 kΩ resistor in the hand-wired build; directly on the carrier PCB). A closed relay pulls its NO pin LOW. Two MCP23017s give 32 inputs, one per
circuit, so the tester checks all 64 pins (32 circuits).

1. **Save:** reads every relay's current state from the RelayBox (`XX2`) so it can put them back afterwards.
2. **Polarity:** sets all relays with `XX0`, then all with `XX1`, and counts the closed circuits each
   time. That tells it which command closes a contact, so the result doesn't depend on whether the relay
   boards are active-low.
3. **Baseline:** opens all relays. Any circuit still closed is **STUCK CLOSED** (welded contact or NO
   shorted to COM).
4. **One relay at a time:** closes relay *n*, reads all 32 inputs, then opens it again.
5. **Restore:** writes back the states saved in step 1.

| Result | Meaning |
|---|---|
| **OK** | Only circuit *n* closed when relay *n* was commanded, and it opened again. |
| **NO CONTACT** | Relay *n* was commanded but nothing closed: dead relay, broken wire or open contact. |
| **MISWIRED** | A different circuit closed instead: wiring or pin mapping mismatch (the details screen says which). |
| **SHORTED** | Circuit *n* closed together with others: NO wires shorted together or a mapping overlap. |
| **STUCK CLOSED** | Closed while commanded open, or didn't reopen. |
| **NO REPLY** | The RelayBox didn't answer the UDP command for that relay. |

**Limitation of 32 inputs:** all COM pins are joined in the tester, so a swapped COM wire, or a short
between two COM pins, can't be detected. Full COM checking would need 64 inputs (4× MCP23017).

## Hardware (hand-wired, no PCB)

There is also a **two-layer** through-hole carrier PCB (Rev D, 124 x 102 mm), made by JLCPCB. The RP2350-ETH and the two MCP23017 boards plug into it and a TP4056 USB-C module charges a LiPo.
It uses a different GPIO assignment for the buttons and the backlight (see its README). See [pcb/README.md](pcb/README.md), and
[case/README.md](case/README.md) for its 3D-printed case. This section
describes the hand-wired build from modules.

### Bill of materials

| Ref | Part | Notes |
|---|---|---|
| U1 | Waveshare RP2350-ETH | RP2350A + CH9120 Ethernet (on-board) |
| U2, U3 | Waveshare MCP23017 IO Expansion Board | U2: all address pads open (0x27). U3: short A0 (0x26) |
| DS1 | Waveshare 1.9inch LCD Module | ST7789V2, 170×320, SPI, 3.3 V |
| J1 | DRC16-70S | Mates with the RelayBox DRC16-70P |
| RN1–RN4 | 8× 1 kΩ isolated resistor network, DIP-16 (e.g. 4116R-1-102) | Or 32 discrete 1 kΩ resistors |
| M1 | IP5306 18650 charger/boost module, USB-C | Charges the cell, 5 V output |
| BT1 | 18650 Li-ion cell, **protected**, + holder | |
| SW1 | Slide/toggle switch | Power |
| SW2–SW4 | Momentary push buttons | UP, NEXT, START |
| D1 | SS14 (or 1N5819) Schottky | 5 V → VSYS |
| D2 | 1N4148 | Across the buzzer |
| BZ1 | Active buzzer, 5 V | |
| Q1 | S8050 / 2N3904 NPN | Buzzer driver |
| R1, R2 | 100 kΩ | Battery voltage divider |
| R3 | 1 kΩ | Q1 base |
| R4 | 10 kΩ | Q1 base pull-down |
| C1 | 100 nF | Battery sense filter |

### RP2350-ETH connections

| Pin | GPIO | Connects to |
|---|---|---|
| 24 | GP0 | LCD DC |
| 23 | GP1 | LCD CS |
| 21 | GP2 | LCD CLK |
| 20 | GP3 | LCD DIN |
| 19 | GP4 | I2C SDA → U2 and U3 SDA |
| 18 | GP5 | I2C SCL → U2 and U3 SCL |
| 16 | GP6 | LCD RST |
| 15 | GP7 | SW2 UP → GND |
| 14 | GP8 | SW3 NEXT → GND |
| 13 | GP9 | SW4 START → GND |
| 12 | GP22 | LCD BL |
| 10 | GP26/ADC0 | Battery sense (R1/R2 divider midpoint) |
| 9 | GP27 | R3 → Q1 base (buzzer) |
| 2 | VSYS | D1 cathode (5 V from SW1 through D1) |
| 5 | 3V3(OUT) | +3V3 → U2, U3, LCD VCC |
| 3, 8, 17, 22 | GND / AGND | GND |
| — | GP17–GP21 | CH9120, on-board, nothing to wire |

GP28 is spare. Pins 1 (VBUS), 4 (3V3_EN), 6 (ADC_VREF) and 11 (RUN) are not connected.

### Test connector J1 (DRC16-70S)

Same pin numbers as the RelayBox J2. Every COM pin goes to GND; every NO pin goes through 1 kΩ to the
listed input. Pins 7, 8, 21, 22, 35 and 36 are unused.

| Relay | COM | NO | Input | | Relay | COM | NO | Input |
|---|---|---|---|---|---|---|---|---|
| R1 | 50 | 64 | U2 GPA0 | | R17 | 57 | 58 | U3 GPA0 |
| R2 | 65 | 66 | U2 GPA1 | | R18 | 43 | 44 | U3 GPA1 |
| R3 | 51 | 52 | U2 GPA2 | | R19 | 29 | 30 | U3 GPA2 |
| R4 | 37 | 38 | U2 GPA3 | | R20 | 59 | 60 | U3 GPA3 |
| R5 | 67 | 68 | U2 GPA4 | | R21 | 45 | 46 | U3 GPA4 |
| R6 | 53 | 54 | U2 GPA5 | | R22 | 61 | 62 | U3 GPA5 |
| R7 | 69 | 70 | U2 GPA6 | | R23 | 47 | 48 | U3 GPA6 |
| R8 | 55 | 56 | U2 GPA7 | | R24 | 49 | 63 | U3 GPA7 |
| R9 | 13 | 14 | U2 GPB0 | | R25 | 5 | 6 | U3 GPB0 |
| R10 | 27 | 28 | U2 GPB1 | | R26 | 19 | 20 | U3 GPB1 |
| R11 | 41 | 42 | U2 GPB2 | | R27 | 33 | 34 | U3 GPB2 |
| R12 | 11 | 12 | U2 GPB3 | | R28 | 3 | 4 | U3 GPB3 |
| R13 | 25 | 26 | U2 GPB4 | | R29 | 17 | 18 | U3 GPB4 |
| R14 | 39 | 40 | U2 GPB5 | | R30 | 31 | 32 | U3 GPB5 |
| R15 | 9 | 10 | U2 GPB6 | | R31 | 1 | 2 | U3 GPB6 |
| R16 | 23 | 24 | U2 GPB7 | | R32 | 15 | 16 | U3 GPB7 |

Resistor networks: RN1 = R1–R8, RN2 = R9–R16, RN3 = R17–R24, RN4 = R25–R32. Resistor *k* sits between
pin *k* (NO side) and pin 17−*k* (MCP side).

### Power

18650 → M1 (USB-C charging, 5 V boost) → SW1 → +5V → D1 → U1 VSYS. D1 lets the tester stay on the
battery while USB is plugged in for programming, and stops either source back-feeding the other. The
buzzer runs from +5V. R1/R2 halve the cell voltage for GP26, which drives the LCD battery gauge. At
about 5 % the tester shows a low-battery warning.

For this build, set `HAS_VREF` to 0 in `firmware/src/pins.h`. The firmware default is 1 for the
carrier PCB, which measures its sagging 3.3 V rail against a 2.048 V reference on GP28. The boost
here keeps the rail at a steady 3.3 V, and GP28 is not connected.

`pins.h` also follows the carrier PCB for the buttons and the backlight: UP = GP7, NEXT = GP8,
START = GP9, backlight = GP22. Wire this build the same way, or change `pins.h` to match your wiring.

## Firmware

Build and flash with PlatformIO:

```
cd firmware
pio run                      # builds .pio/build/rp2350eth/firmware.uf2
pio run -t upload            # or hold BOOT, plug USB, copy firmware.uf2 to the RP2350 drive
```

The USB serial port (115200 baud) prints a detailed report after each test.

### Using the tester

1. Plug J1 into the RelayBox's DRC16 and connect the two RJ45 ports with an Ethernet cable. Power both.
2. **Setup screen:** enter the RelayBox IP address digit by digit, shown as `192.168.000.010`
   (default 192.168.0.10). The UDP port is fixed at 8888.
   - **UP**: highlighted digit +1 (hold to repeat).
   - **NEXT**: short press = next digit; hold = digit −1 (repeats).
   - **START**: connect and run the test.

   Digits wrap between 9 and 0, and each address number is capped at 255. The IP is saved to flash
   2 seconds after the last edit, and again on START, so it's still there after a power cycle.
3. The tester takes `.254` in the RelayBox's /24 subnet (or `.253` if the box is `.254`). It writes that
   to the CH9120 only when the target changes, then sends `VERSION` to check the link.
4. **Test screen:** a live 8×4 grid R1–R32 shows each relay as it's tested. Two short beeps = pass,
   three long beeps = fail.
5. **Summary screen:** **START** = retest, **NEXT** = step through each fault in detail, **UP** = back to setup.

The RelayBox's relays are returned to the states they were in before the test.

## Notes

- The tester's inputs are 3.3 V logic. Only connect J1 to the RelayBox with its field cable unplugged, never to live wiring.
- The two units connect with a direct cable. If the link LEDs stay off, use a small Ethernet switch
  between them, in case one end doesn't support auto-MDIX.
- The CH9120 is set to UDP client mode: target = RelayBox IP:port, local port 8890.
- The RelayBox commands have no authentication, so keep the test link isolated.
