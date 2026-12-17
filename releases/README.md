# Firmware releases

Ready-to-flash builds, so a box can be flashed without PlatformIO. Each one was built from the commit
listed, by `make_release.sh`.

| File | Device | Version | Built from | How to flash |
|---|---|---|---|---|
| `RelayBox-2.0.2.uf2` | RelayBox (Pico + W5100S) | 2.0.2 | `b677ee2` | First install over USB: see below |
| `RelayBox-2.0.2.bin` | RelayBox | 2.0.2 | `b677ee2` | Over Ethernet: `python3 ../RelayBox/firmware/tools/relaybox.py <IPs> flash RelayBox-2.0.2.bin` |
| `RelayBox-2.0.1.uf2` | RelayBox (Pico + W5100S) | 2.0.1 | `6b29c72` | First install over USB: see below |
| `RelayBox-2.0.1.bin` | RelayBox | 2.0.1 | `6b29c72` | Over Ethernet: `python3 ../RelayBox/firmware/tools/relaybox.py <IPs> flash RelayBox-2.0.1.bin` |
| `RelayBox-2.0.0.uf2` | RelayBox (Pico + W5100S) | 2.0.0 | `fd009e4` | First install over USB: see below |
| `RelayBox-2.0.0.bin` | RelayBox | 2.0.0 | `fd009e4` | Over Ethernet: `python3 ../RelayBox/firmware/tools/relaybox.py <IPs> flash RelayBox-2.0.0.bin` |
| `RelayBoxTester-1.0.0.uf2` | RelayBox Tester (RP2350-ETH) | 1.0.0 | `fd009e4` | Over USB: see below |

Check a download with `sha256sum -c SHA256SUMS` (Linux/macOS) or `certutil -hashfile <file> SHA256`
(Windows) against [SHA256SUMS](SHA256SUMS).

## Flashing a .uf2 over USB

### On Windows, with flash_usb.cmd

Needs nothing installed (no PlatformIO, no Python): it uses the PowerShell built into Windows 10 and 11.
Keep `flash_usb.cmd` and `flash_usb.ps1` in the same folder as the `.uf2` files.

1. Double-click `flash_usb.cmd` and pick the file by number, or drop a `.uf2` onto `flash_usb.cmd`.
2. **RelayBox:** it offers to set the box's IP address, subnet mask, gateway and MAC in the same step. Say
   yes for a new box: the box then starts on its real address, with no network setup afterwards. Press
   Enter at the MAC prompt to keep the box's own unique `02:…` address. The settings replace the network
   settings stored on the box; its relay states are kept. Say no to keep a box's current settings. This
   needs RelayBox firmware **2.0.2 or later**: the settings go into a page of the firmware image, and the
   box takes them over once at its first start. The tools don't offer it for older images. (Before 2.0.2
   the tools wrote the settings straight into the box's settings store, which the bootloader doesn't erase,
   so on a Pico that already held settings the old and new values got mixed.)
3. Follow the prompts. For a RelayBox it asks you to disconnect the 5 V supply.
4. The tool restarts the board into its bootloader through its USB serial port, so you don't have to open
   the box to reach the button. A blank board, or one whose firmware has crashed, has no serial port: the
   tool then asks you to hold BOOTSEL (BOOT on the tester) while plugging in USB.
5. Before writing anything, it checks that the file is built for the board's chip: RelayBox files only go
   onto the RelayBox's RP2040, and tester files only onto the tester's RP2350.
6. It reports when the board has taken the image and restarted. **RelayBox:** unplug USB at once, then
   reconnect the 5 V supply.

If Windows SmartScreen warns about a downloaded file, choose **More info → Run anyway**.

### On Linux, with flash_usb.py

The same tool for Linux: Python 3 only, no packages, no PlatformIO. It asks the same questions, does the
same checks, and can write a RelayBox's IP, mask, gateway and MAC in the same step.

```
./flash_usb.py                                    # pick a .uf2 from this folder, then follow the prompts
./flash_usb.py RelayBox-2.0.1.uf2 --ip 10.1.20.31 # with settings, without asking for them
                                                  # (--mask, default 255.255.255.0; --gw, default the
                                                  #  subnet's first address; --mac, default automatic)
./flash_usb.py RelayBox-2.0.1.uf2 --ip 10.1.20.31 --save box31.uf2   # only write the image to a file
```

- Restarting the board without the button needs access to its USB serial port (`/dev/ttyACM*`). Join the
  `dialout` group once: `sudo usermod -aG dialout $USER`, then log out and in. Without that, the tool asks
  for the BOOTSEL button instead.
- The flashing drive is mounted by the desktop, or by `udisksctl` when nothing mounts it.
- To set or change a box's address over Ethernet on Linux, use `relaybox.py find` and `set`
  (see [RelayBox/firmware/README.md](../RelayBox/firmware/README.md)).

### By hand (any computer)

1. **RelayBox:** disconnect its 5 V supply first. It feeds the Pico's VBUS directly and would back-feed
   the PC's USB port.
2. Hold the **BOOTSEL** button on the Pico board, or on the tester's RP2350-ETH, and plug it into the PC by USB.
   Then release the button. A drive appears (**RPI-RP2** for the RelayBox, **RP2350** for the tester).
3. Copy the `.uf2` onto that drive. It disappears when the firmware is installed and the board restarts.
4. **RelayBox:** unplug USB at once, then reconnect its 5 V supply.

Don't swap the files. A RelayBox refuses the wrong image over Ethernet, but over USB a board takes
whatever `.uf2` it is given, as long as it was built for its chip.

## Setting a RelayBox's address over Ethernet, on Windows: setup_box.cmd

To set up or change a box that already runs firmware 2.x, without opening it and without Python
(`relaybox.py find` / `set` do the same). Keep `setup_box.cmd` and `setup_box.ps1` together.

1. Connect the box's Ethernet to the same network (or switch) as the PC, and double-click `setup_box.cmd`.
2. It lists every box that answers, by MAC, even ones whose IP doesn't fit the PC's subnet. New boxes
   show as `(new)` on 192.168.0.250.
3. Pick one, and enter its IP address, subnet mask, gateway and MAC. Press Enter to keep a value. The tool
   warns if the IP is already in use, and refuses a MAC that another box has.
4. It sends the settings to that box only (addressed by MAC), waits for the box to restart, and shows the
   settings it came back on. For the next new box it suggests the next IP address.

If no box is listed: Windows Firewall may be dropping the boxes' broadcast answers. Allow
**Windows PowerShell** if Windows asks, or give the PC an address in the box's subnet (for a new box,
for example 192.168.0.1 / 255.255.255.0).

## Testing a RelayBox's relays, on Windows: test_relays.cmd

After assembly, double-click `test_relays.cmd` (keep `test_relays.ps1` with it) and enter the box's IP.
It switches the 32 relays one at a time over UDP. In step mode (`s`) you confirm each click, and it lists
any relay that didn't answer or switch, by module and channel (for example `R5 (K1 CH4)`). The PC needs an
address in the box's subnet. On Linux: `relaybox.py <IP> test`. Details are in
[RelayBox/firmware/README.md](../RelayBox/firmware/README.md#testing-the-relays-after-assembly).

## Adding a release

1. Bump `custom_fw_version` in the project's `platformio.ini` and commit the change.
2. Run `./make_release.sh relaybox` or `./make_release.sh tester`. It does a clean build, copies the
   files here under the new version, and refreshes `SHA256SUMS`. It refuses to overwrite an existing
   version, or to build from uncommitted source.
3. Add a line to the table above with the commit it printed, then commit this folder.

Older releases stay here, so a box can always be put back on a known version.
