# Firmware releases

Ready-to-flash builds, so a box can be flashed without PlatformIO. Each one was built from the commit
listed, by `make_release.sh`.

| File | Device | Version | Built from | How to flash |
|---|---|---|---|---|
| `RelayBox-2.0.1.uf2` | RelayBox (Pico + W5100S) | 2.0.1 | `6b29c72` | First install over USB: see below |
| `RelayBox-2.0.1.bin` | RelayBox | 2.0.1 | `6b29c72` | Over Ethernet: `python3 ../RelayBox/firmware/tools/relaybox.py <IPs> flash RelayBox-2.0.1.bin` |
| `RelayBox-2.0.0.uf2` | RelayBox (Pico + W5100S) | 2.0.0 | `fd009e4` | First install over USB: see below |
| `RelayBox-2.0.0.bin` | RelayBox | 2.0.0 | `fd009e4` | Over Ethernet: `python3 ../RelayBox/firmware/tools/relaybox.py <IPs> flash RelayBox-2.0.0.bin` |
| `RelayBoxTester-1.0.0.uf2` | RelayBox Tester (RP2350-ETH) | 1.0.0 | `fd009e4` | Over USB: see below |

Check a download with `sha256sum -c SHA256SUMS` (Linux/macOS) or `certutil -hashfile <file> SHA256`
(Windows) against [SHA256SUMS](SHA256SUMS).

## Flashing a .uf2 over USB

1. **RelayBox:** disconnect its 5 V supply first. It feeds the Pico's VBUS directly and would back-feed
   the PC's USB port.
2. Hold the **BOOTSEL** button on the Pico board, or on the tester's RP2350-ETH, and plug it into the PC by USB.
   Then release the button. A drive appears (**RPI-RP2** for the RelayBox, **RP2350** for the tester).
3. Copy the `.uf2` onto that drive. It disappears when the firmware is installed and the board restarts.
4. **RelayBox:** unplug USB at once, then reconnect its 5 V supply.

Don't swap the files. A RelayBox refuses the wrong image over Ethernet, but over USB a board takes
whatever `.uf2` it is given, as long as it was built for its chip.

## Adding a release

1. Bump `custom_fw_version` in the project's `platformio.ini` and commit the change.
2. Run `./make_release.sh relaybox` or `./make_release.sh tester`. It does a clean build, copies the
   files here under the new version, and refreshes `SHA256SUMS`. It refuses to overwrite an existing
   version, or to build from uncommitted source.
3. Add a line to the table above with the commit it printed, then commit this folder.

Older releases stay here, so a box can always be put back on a known version.
