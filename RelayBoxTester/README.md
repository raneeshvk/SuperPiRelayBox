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
 │ COM/NO        │                     │ NO pins  → MCP input       │
 └───────────────┘                     └────────────────────────────┘
```

- `pcb/`: the carrier PCB (two-layer, made by JLCPCB): schematic, board, Gerbers. See [pcb/README.md](pcb/README.md).
- `case/`: the 3D-printed case. See [case/README.md](case/README.md).
- `firmware/`: PlatformIO project for the RP2350-ETH (Arduino, earlephilhower core).

## How the test works

All 32 COM pins are tied to the tester's GND. Each NO pin goes straight to an MCP23017 input with its
pull-up on. A closed relay pulls its NO pin LOW. Two MCP23017s give 32 inputs, one per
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

## Hardware

The tester is built on the carrier PCB: the RP2350-ETH and the two MCP23017 boards plug into it, and a
TP4056 USB-C module charges a LiPo held in the case lid. Parts list, assembly and ordering are in
[pcb/README.md](pcb/README.md); the case is in [case/README.md](case/README.md).

### Test connector wiring (DRC16-70S)

Same pin numbers as the RelayBox J2. Every COM pin goes to GND; every NO pin goes to the listed
MCP23017 input (U2 at 0x27, U3 at 0x26). Pins 7, 8, 21, 22, 35 and 36 are unused. Use this table to
meter the cable after soldering it to J1.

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

## Firmware

Build and flash with PlatformIO:

```
cd firmware
pio run                      # builds .pio/build/rp2350eth/firmware.uf2
pio run -t upload            # or hold BOOT, plug USB, copy firmware.uf2 to the RP2350 drive
```

On a Windows PC without PlatformIO, install the ready-built `RelayBoxTester-<version>.uf2` with
`flash_usb.cmd` from [releases/](../releases/README.md).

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
