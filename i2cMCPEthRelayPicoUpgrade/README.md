# Relay box firmware (RP2040 + W5x00 + 2× MCP23017)

## Network configuration

The MAC, IP, netmask, gateway, DNS, UDP port and OTA server can all be set to
any value over **USB serial (115200)** or over **UDP** (default port 8888).
Commands are text lines that end with a newline and are case-insensitive:

```
SHOW
SET MAC 02:1A:2B:3C:4D:5E
SET IP 10.1.20.31
SET MASK 255.255.255.0
SET GW 10.1.20.1
SET DNS 10.1.0.2
SET PORT 8888
SET OTAURL http://10.1.0.5:8000/relaybox/manifest.txt
SET OTAINT 60          # check for updates every 60 min (0 = off)
SAVE                   # write to flash
REBOOT                 # network settings take effect after a reboot
```

`SET` only changes the settings in RAM, so nothing is kept until you send `SAVE`.
MAC values with the multicast bit set (odd first byte) are rejected. For
self-assigned addresses, use a locally administered MAC (first byte `x2`, `x6`,
`xA` or `xE`).

The legacy relay protocol has not changed: `XX0` (off), `XX1` (on) and `XX2`
(status), where XX is the pin `00`–`1f`, with no newline needed. The old serial
`XX9` preset (16 fixed addresses) still works.

Boxes that already run the old firmware keep their MAC, IP and relay state.
The new fields (mask, gateway, DNS) start from the values that were previously
hard-coded: `255.255.255.0`, `192.168.0.1` and `8.8.8.8`.

## Network firmware upgrade (OTA)

Each box downloads `manifest.txt` from the central HTTP server:

```
version=1.2.0
file=firmware-1.2.0.bin
md5=<md5 of the file>
```

When `version` is newer than the running firmware, the box downloads the image
and checks its length and MD5. It then stages the image in its LittleFS area,
saves the relay states and reboots. The bootloader applies the image on that
boot. If the download fails, the box keeps running the current firmware. A
check runs at three points:

* 1–2 min after boot, then every `OTAINT` minutes (only when `OTAINT` > 0)
* on `OTA CHECK` over serial or UDP
* on `OTA FORCE`, which installs the image even if it is not newer (for rollbacks)

The manifest request includes `?mac=...&ver=...`, so the server access log
shows which box is running which version. To run different groups of boxes on
different versions, point each group's `OTAURL` at its own manifest.

### Releasing a new version

PlatformIO is only needed on the build machine. The OTA server can run Linux
or Windows with nothing but **Python 3** (no extra packages). On Windows,
install it from python.org or the Microsoft Store, and type `py` instead of
`python3` in the commands below.

**On the build machine (PlatformIO):**

1. Bump `custom_fw_version` in `platformio.ini`.
2. Run `pio run`. This creates `.pio/build/pico/firmware.bin`. An upload
   (`pio run -t upload`) leaves only the `.uf2`, so run plain `pio run` too.
3. Copy `firmware.bin` to the server. The first time, also copy
   `tools/publish.py` and `tools/relayctl.py`.

**On the OTA server (Linux or Windows):**

4. Publish the image. The version is read from inside `firmware.bin`:
   ```
   python3 publish.py /srv/relaybox --bin firmware.bin              # Linux
   py publish.py C:\relaybox --bin firmware.bin                     # Windows
   ```
5. Serve that folder over HTTP. Any web server works (nginx, Apache, IIS). Or
   use the built-in one, which keeps running until Ctrl+C:
   ```
   python3 publish.py /srv/relaybox --bin firmware.bin --serve 8000
   ```
   On Windows, allow the port through the firewall when prompted.
6. Point each box at the server once (over USB or UDP), then save:
   ```
   python3 relayctl.py 10.1.20.10-40 SET OTAURL http://10.1.0.5:8000/manifest.txt
   python3 relayctl.py 10.1.20.10-40 SAVE
   ```
7. Push the update now, or let the boxes pick it up on their next `OTAINT` check:
   ```
   python3 relayctl.py 10.1.20.10-40 OTA CHECK
   ```
   Each box replies `OTA staged, rebooting`, `OTA up to date` or `OTA failed`.
   Check the result with `python3 relayctl.py 10.1.20.10-40 VERSION`.

`relayctl.py` sends any command to a list or range of boxes (`SHOW`, `SET ...`,
`VERSION`, `OTA CHECK`).

## Configuring a box without PlatformIO

Open `tools/relaybox-setup.html` in **Chrome or Edge** (Windows, Linux or
macOS) and plug the box in by USB. Click *Connect to box*, fill in the IP
address (*From IP* generates a unique MAC), then click *Save to box and
restart*. On Linux, your user must be allowed to open serial ports:
`sudo usermod -aG dialout $USER`, then log out and back in.

The same page can put a box into USB firmware mode. Copy `firmware.uf2` to the
`RPI-RP2` drive that appears, which is useful if a box ever needs reflashing
by hand.

### Notes

* The first install of this firmware on each box has to be done over USB.
  The old firmware has no network update support.
* The W5x00 chip has no TLS, so updates use plain HTTP. The MD5 check catches
  corrupted downloads but does not prove who made the image. Like relay
  control, configuration and OTA commands have no authentication, so keep the
  boxes and the OTA server on a trusted or isolated network.
* LittleFS uses 1 MB of flash (`board_build.filesystem_size`), which limits the
  firmware to about 1 MB.
