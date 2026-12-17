# RelayBox firmware 2.x (Pico + W5x00 + 2× MCP23017)

Everything is done over Ethernet with one script, `tools/relaybox.py`. It needs Python 3 and nothing
else, so it runs on Linux, Windows (`py` instead of `python3`) and macOS. There is no OTA server, no
manifest, and nothing to configure on the box beforehand.

| Task | Command |
|---|---|
| List every box on the network | `python3 relaybox.py find` |
| Firmware version of each box | `python3 relaybox.py 10.1.20.10-40 version` |
| Show one box | `python3 relaybox.py 10.1.20.31 info` |
| Change its address | `python3 relaybox.py 10.1.20.31 set ip=10.1.20.40 gw=10.1.20.1 mask=255.255.255.0` |
| Same, when its IP is unknown or unreachable | `python3 relaybox.py 02:1A:2B:3C:4D:5E set ip=10.1.20.40` |
| Restart boxes | `python3 relaybox.py 10.1.20.10-40 reboot` |
| Flash new firmware | `python3 relaybox.py 10.1.20.10-40 flash firmware.bin` |
| Test every relay after assembly | `python3 relaybox.py 10.1.20.31 test` |

Targets can be one IP, a list (`10.1.20.31,10.1.20.35`), a last-octet range (`10.1.20.10-40`), or, for
every command except `flash` and `test`, a MAC address.

`version` prints each box's firmware version, for example `10.1.20.31  2.0.0`. Boxes still on 1.x answer
it too (they print `1.1.0`), so it shows which ones still need the one-time upgrade below. `find` and
`info` also start with the version: `RelayBox 2.0.0 mac=…`.

## Relay control (unchanged)

UDP port 8888 and USB serial: `XX0` drives the relay's input LOW, `XX1` HIGH, `XX2` reads it, where XX
is the relay number minus 1 in hex (`00` = R1 … `1f` = R32). The box answers `0` or `1`, the pin level it
reads back. The relay modules have active-low inputs, so **`XX0` energises a relay and `XX1` releases
it**. Relay states survive restarts and power cuts: they are saved at most every 10 minutes, and always
before a restart or a firmware install.

## Testing the relays after assembly

`python3 relaybox.py 10.1.20.31 test` on Linux, or `test_relays.cmd` from
[releases/](../../releases/README.md) on Windows (nothing to install), switches the relays one at a time:

- `s`, step: each relay goes on, you answer whether it clicked and its LED lit, then it goes off.
- `a`, automatic: each relay on for about a second while you watch.
- `5 on`, `5 off`, `off` (all off) and `st` (the state of all 32) for single checks.

Each relay is shown with its module and channel, for example `R5 (K1 CH4)`. At the end it lists every
relay that didn't answer, read back the wrong level, or wasn't seen to switch, and on quitting it puts the
relays back as they were. The box's answers show that it carried out each command. Only your eyes and ears
show that the relay itself switched; the RelayBox Tester checks the contacts too. If `1` turns out to be
what clicks a relay on some box, run with `--on 1` (`-On 1` on Windows).

## Setting the address

`set` takes any of `ip=`, `mask=`, `gw=`, `mac=` and `port=`. The box checks them all, saves them,
answers `OK restarting` and comes back on the new settings within a few seconds. If any value is invalid
it answers `ERR ...` and changes nothing. `port=` moves both the relay port and the tool's port, so pass
`--port` to `relaybox.py` afterwards.

`find` uses broadcast, and each box answers by broadcast, so it lists boxes even when their IP doesn't
match your subnet. `set` or `reboot` addressed to a MAC works the same way. That's how you rescue a box with
a mistyped IP, as long as your PC is on the same network segment.

A box that has never been configured starts on **192.168.0.250**, with a MAC made from the Pico's unique
ID (`02:…`, different on every box). After its first install (see *First install over USB*), run `find`
and `set` its real address. Configure new boxes one at a time, because they all start on the same IP.

## Flashing

Build with `pio run` and use `.pio/build/pico/firmware.bin`. Bump `custom_fw_version` in
`platformio.ini` for each release, so you can see which boxes have it.

```
python3 relaybox.py 10.1.20.10-40 flash .pio/build/pico/firmware.bin
```

The tool sends the image to each box over TCP (same port, 8888). The box checks it before installing:

- the size fits, and the MD5 matches what the tool sent;
- it is an **RP2040** image, so the RelayBox Tester's RP2350 firmware is refused;
- it is **RelayBox** firmware: the image must contain the `#RelayBoxFirmware!` marker that every 2.x
  build carries.

Only then is the image staged. The box restarts, the bootloader installs it, and the box comes back
running it. The tool waits for each box to report the new version and prints `running 2.0.1` or
`did not come back`. If the upload is cut off or a check fails, the box keeps running its current
firmware. A box being flashed doesn't answer relay commands for the few seconds the upload takes.

The tool runs the same checks first, so a wrong file is refused before anything is sent.

## Upgrading boxes that run 1.x

Firmware 1.x can't accept a pushed image. Move each box to 2.x once, using either of these:

- **USB:** see *First install over USB* below.
- **The 1.x pull OTA, one last time:** get the old tools from git
  (`git show 501fea0:RelayBox/firmware/tools/publish.py > publish.py`, and the same for `relayctl.py`),
  publish the 2.x `firmware.bin` with `publish.py` exactly as before, then run
  `python3 relayctl.py 10.1.20.10-40 OTA CHECK`.

The upgrade keeps each box's MAC, IP, mask, gateway, port and relay states, because the EEPROM layout is
unchanged. Firmware 1.x images don't carry the marker, so a 2.x box refuses them; to go back to 1.x,
use USB.

## First install over USB

Needed once for a new box (blank Pico) or a box still on 1.x, and to recover a box that no longer
answers on the network.

> **Never connect USB while the box's 5 V supply (J1) is connected.** J1 feeds the Pico board's VBUS
> directly, so the supply would back-feed into the PC's USB port.

On a Windows PC without PlatformIO, use `flash_usb.cmd` with the ready-built `.uf2` in
[releases/](../../releases/README.md) instead. It does steps 3 and 4 for you, checks that the image
matches the board, and with firmware 2.0.2 or later can write the box's IP, mask, gateway and MAC in the
same step, which replaces step 6. They go into a settings page inside the firmware image; the box copies
them into its stored settings once, at its first start, so a later `set` is not undone by a restart. `setup_box.cmd` there does step 6 over Ethernet. On Linux, `flash_usb.py` there does the same
as `flash_usb.cmd`. By hand:

1. Build: `pio run` creates `.pio/build/pico/firmware.uf2`, or take `RelayBox-<version>.uf2` from `releases/`.
2. Disconnect the box's 5 V supply. Ethernet can stay connected.
3. On the W5100S-EVB-Pico inside the box, hold the white **BOOTSEL** button, plug USB into the PC, then
   release it. A drive named **RPI-RP2** appears; no driver is needed.
4. Copy `firmware.uf2` onto that drive. It disappears a second later: the firmware is installed and the
   Pico restarts.
5. **Unplug USB straight away**, then reconnect the 5 V supply. On USB alone the relay boards run from
   the PC's port, and a box that restores energised relays can draw far more than a USB port supplies.
6. `python3 relaybox.py find`. A new box answers on 192.168.0.250: give it its address with
   `python3 relaybox.py 192.168.0.250 set ip=… gw=…` (one new box at a time). A box upgraded from 1.x
   keeps its MAC, IP and relay states.

After this, updates go over Ethernet with `relaybox.py … flash`.

## What 2.0 removed

The pull OTA (`OTAURL`, `OTAINT`, `manifest.txt`, `publish.py`), the text configuration commands over
UDP and USB serial (`SHOW`, `SET … `, `SAVE`, …), `relayctl.py`, the WebSerial setup page, and the
serial `XX9` address presets. USB serial now carries only the relay commands.

## Security

Like relay control, configuration, reboot and flashing have no password. Anyone who can reach UDP/TCP
port 8888 can change or reflash a box. Keep the boxes on a trusted or isolated network.

## Under the hood

One port, default 8888, for both UDP and TCP:

| Protocol | Request | Reply |
|---|---|---|
| UDP | `XX0` / `XX1` / `XX2` | `0` or `1` |
| UDP | `VERSION` | `2.0.0` |
| UDP | `INFO` | `RelayBox 2.0.0 mac=… ip=… mask=… gw=… port=8888 relays=XXXXXXXX` |
| UDP | `FIND` | the same line, sent to 255.255.255.255 |
| UDP | `SET ip=… mask=… gw=… mac=… port=…` | `OK restarting` or `ERR …` |
| UDP | `REBOOT` | `OK restarting` |
| TCP | `FLASH <size> <md5>\n` then the image | `OK` (then it restarts) or `ERR …` |

`VERSION`, `INFO`, `SET` and `REBOOT` also accept `to=<MAC>`: only that box acts, and it replies by
broadcast.
`relays=` is the 32 relay states as hex, relay 0x1f first.
