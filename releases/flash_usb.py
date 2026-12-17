#!/usr/bin/env python3
"""Install RelayBox or RelayBox Tester firmware (.uf2) over USB on Linux, and optionally give a RelayBox its
IP address, subnet mask, gateway and MAC in the same step. The Linux counterpart of flash_usb.cmd.
Python 3 only, no packages.

  ./flash_usb.py                        pick a .uf2 from this folder, then follow the prompts
  ./flash_usb.py RelayBox-2.0.1.uf2     flash that file (asks whether to set IP and MAC)
  ./flash_usb.py RelayBox-2.0.1.uf2 --ip 10.1.20.31 [--mask 255.255.255.0] [--gw 10.1.20.1] [--mac 02:...]
                                        flash it with these settings, without asking for them
  ./flash_usb.py RelayBox-2.0.1.uf2 --ip 10.1.20.31 --save box31.uf2
                                        only write the image with the settings to a file, to copy by hand

The board is restarted into its USB bootloader through its USB serial port (/dev/ttyACM*, which needs the
dialout group). A board with no firmware yet has no serial port: hold BOOTSEL while plugging it in. The
bootloader drive (RPI-RP2 or RP2350) is found by its label, and mounted with udisksctl if the desktop has
not mounted it already. Over Ethernet, set or change a box's IP and MAC with relaybox.py find / set.
"""
import argparse
import glob
import os
import re
import struct
import subprocess
import sys
import termios
import fcntl
import time

HERE = os.path.dirname(os.path.abspath(__file__))

# The two boards, by chip. drive = the bootloader drive's label.
CHIPS = {
    "RP2040": {"drive": "RPI-RP2", "board": "RelayBox (W5100S-EVB-Pico)", "button": "BOOTSEL"},
    "RP2350": {"drive": "RP2350", "board": "RelayBox Tester (RP2350-ETH)", "button": "BOOT"},
}
UF2_MAGIC = (0x0A324655, 0x9E5D5157, 0x0AB16F30)
FAMILY_RP2040 = 0xE48BFF56
FAMILIES_RP2350 = (0xE48BFF59, 0xE48BFF5A, 0xE48BFF5B)

# RelayBox firmware 2.0.2 and later carries a settings page inside its image: one 256-byte UF2 block that
# starts with SETTINGS_MARKER (UsbSettings in RelayBox/firmware/src/config.cpp). The tool fills it in:
#   0..15 marker   16..19 id (random, 0 = none)   20..25 MAC (all FF = automatic)   26..29 IP
#   30..33 mask    34..37 gateway                 38..39 UDP port (little-endian)
# At its next start the box copies them into its stored settings, once per id. Being part of the image,
# the page is erased and written like the rest of it. (Earlier tools added a block aimed straight at the
# stored settings; the bootloader does not erase that sector, so the new bits mixed with the old ones.)
SETTINGS_MARKER = b"RelayBoxSettings"
UDP_PORT = 8888


def fail(msg):
    print("\nFAILED: " + msg, file=sys.stderr)
    sys.exit(1)


def wait_until(test, seconds):
    """Calls test() every half second until it returns something truthy, for up to `seconds`."""
    deadline = time.time() + seconds
    while True:
        r = test()
        if r or time.time() >= deadline:
            return r
        time.sleep(0.5)


# ---- the image ------------------------------------------------------------------------------------

def uf2_chip(data):
    """Which chip a .uf2 is for, from the family IDs in its blocks. Also checks it is a well-formed UF2."""
    if not data or len(data) % 512:
        raise ValueError("not a UF2 file")
    families = set()
    for o in range(0, len(data), 512):
        m0, m1, flags = struct.unpack_from("<III", data, o)
        if (m0, m1, struct.unpack_from("<I", data, o + 508)[0]) != UF2_MAGIC:
            raise ValueError("not a UF2 file (bad block at byte %d)" % o)
        if flags & 0x2000:
            families.add(struct.unpack_from("<I", data, o + 28)[0])
    rp2040 = FAMILY_RP2040 in families
    rp2350 = bool(families & set(FAMILIES_RP2350))
    if rp2040 and not rp2350:
        return "RP2040"
    if rp2350 and not rp2040:
        return "RP2350"
    raise ValueError("it doesn't say which chip it is for (UF2 families: %s)"
                     % ", ".join("%08X" % f for f in sorted(families)))


def settings_block(data):
    """Byte offset of the UF2 block that holds the firmware's settings page, or None (firmware before 2.0.2)."""
    found = [o for o in range(0, len(data), 512)
             if struct.unpack_from("<I", data, o + 16)[0] == 256 and data[o + 32:o + 48] == SETTINGS_MARKER]
    return found[0] if len(found) == 1 else None


def with_settings(data, s):
    """A copy of the image with the settings filled into its settings page."""
    o = settings_block(data)
    sid = 0
    while sid in (0, 0xFFFFFFFF):
        sid = struct.unpack("<I", os.urandom(4))[0]
    page = SETTINGS_MARKER + struct.pack("<I6s4s4s4sH", sid, bytes(s["mac"]) if s["mac"] else b"\xff" * 6,
                                         bytes(s["ip"]), bytes(s["mask"]), bytes(s["gw"]), UDP_PORT)
    out = bytearray(data)
    out[o + 32:o + 32 + len(page)] = page
    return bytes(out)


# ---- settings -------------------------------------------------------------------------------------

def parse_ip(text):
    m = re.fullmatch(r"\s*(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\s*", text or "")
    if not m or any(int(x) > 255 for x in m.groups()):
        return None
    return [int(x) for x in m.groups()]


def parse_mask(text):
    m = parse_ip(text)
    bits = "".join("{:08b}".format(b) for b in m) if m else ""
    return m if re.fullmatch(r"1+0*", bits) else None


def parse_mac(text):
    """aa:bb:cc:dd:ee:ff, aa-bb-cc-dd-ee-ff or aabbccddeeff -> 6 ints, if a device (unicast) address."""
    text = (text or "").strip()
    if not re.fullmatch(r"[0-9A-Fa-f]{2}([:-]?[0-9A-Fa-f]{2}){5}", text):
        return None
    h = re.sub(r"[:-]", "", text)
    mac = [int(h[i:i + 2], 16) for i in range(0, 12, 2)]
    if mac in ([0] * 6, [255] * 6) or mac[0] & 1:
        return None
    return mac


def ip_text(b):
    return ".".join(str(x) for x in b)


def mac_text(mac):
    return ":".join("%02X" % x for x in mac) if mac else "automatic"


def first_host(ip, mask):
    net = [a & b for a, b in zip(ip, mask)]
    net[3] = min(net[3] + 1, 255)
    return net


def host_problem(ip, mask):
    """Why ip can't be a device address in its subnet, or None."""
    host = [a & (255 ^ m) for a, m in zip(ip, mask)]
    if mask[3] < 254 and host == [0] * 4:
        return "%s is the subnet's own address, not a device address" % ip_text(ip)
    if mask[3] < 254 and host == [255 ^ m for m in mask]:
        return "%s is the subnet's broadcast address, not a device address" % ip_text(ip)
    return None


def same_subnet(a, b, mask):
    return all((x & m) == (y & m) for x, y, m in zip(a, b, mask))


def settings_from_args(a):
    ip = parse_ip(a.ip)
    if not ip or ip in ([0] * 4, [255] * 4):
        fail("--ip %s is not a valid IP address" % a.ip)
    mask = parse_mask(a.mask)
    if not mask:
        fail("--mask %s is not a valid subnet mask" % a.mask)
    if host_problem(ip, mask):
        fail(host_problem(ip, mask))
    gw = parse_ip(a.gw) if a.gw else first_host(ip, mask)
    if not gw:
        fail("--gw %s is not a valid IP address" % a.gw)
    if not same_subnet(gw, ip, mask):
        print("Note: gateway %s is outside the box's subnet." % ip_text(gw))
    mac = None
    if a.mac and a.mac.lower() != "auto":
        mac = parse_mac(a.mac)
        if not mac:
            fail("--mac %s is not a valid device MAC address (the first byte must be even)" % a.mac)
    return {"ip": ip, "mask": mask, "gw": gw, "mac": mac}


def ask(prompt, default=None):
    v = input("%s [%s]: " % (prompt, default) if default is not None else prompt + ": ").strip()
    return v or (default or "")


def yes_no(prompt, default):
    v = input(prompt + (" (Y/n) " if default else " (y/N) ")).strip()
    return default if not v else v[0] in "Yy"


def read_settings():
    """Asks for IP, mask, gateway and MAC. Returns them, or None if the user does not confirm."""
    while True:
        while True:
            ip = parse_ip(ask("  IP address, e.g. 10.1.20.31"))
            if ip and ip not in ([0] * 4, [255] * 4):
                break
            print("  Not a valid IP address")
        while True:
            mask = parse_mask(ask("  Subnet mask", "255.255.255.0"))
            if mask:
                break
            print("  Not a valid subnet mask, e.g. 255.255.255.0")
        if not host_problem(ip, mask):
            break
        print("  " + host_problem(ip, mask))
    while True:
        gw = parse_ip(ask("  Gateway", ip_text(first_host(ip, mask))))
        if gw:
            break
        print("  Not a valid IP address")
    if not same_subnet(gw, ip, mask):
        print("  Note: gateway %s is outside the box's subnet." % ip_text(gw))
    while True:
        m = input("  MAC address (Enter = automatic: the box's own unique 02:... address): ").strip()
        if not m:
            mac = None
            break
        mac = parse_mac(m)
        if mac:
            break
        print("  Not a valid device MAC address, e.g. 02:1A:2B:3C:4D:5E (the first byte must be even)")
    s = {"ip": ip, "mask": mask, "gw": gw, "mac": mac}
    print("\n  " + describe(s))
    return s if yes_no("  Correct?", True) else None


def describe(s):
    return "The box will start on IP %s, mask %s, gateway %s, MAC %s, UDP port %d." % (
        ip_text(s["ip"]), ip_text(s["mask"]), ip_text(s["gw"]), mac_text(s["mac"]), UDP_PORT)


# ---- the board ------------------------------------------------------------------------------------

def unescape(s):
    return re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)


def boot_drives():
    """Boards in bootloader mode: block devices labelled RPI-RP2 or RP2350, as (device, label, mountpoint)."""
    try:
        out = subprocess.run(["lsblk", "-P", "-o", "PATH,LABEL,MOUNTPOINT"], capture_output=True,
                             text=True).stdout
    except OSError:
        fail("lsblk not found (package util-linux)")
    drives = []
    for line in out.splitlines():
        f = dict(re.findall(r'(\w+)="([^"]*)"', line))
        if f.get("LABEL") in ("RPI-RP2", "RP2350"):
            drives.append((f.get("PATH", ""), f["LABEL"], unescape(f.get("MOUNTPOINT", ""))))
    return drives


def mount(dev):
    """The drive's mount point: the desktop's automount, or udisksctl's."""
    def mounted():
        return next((m for d, _, m in boot_drives() if d == dev and m), None)

    mp = wait_until(mounted, 4)
    if not mp:
        try:
            r = subprocess.run(["udisksctl", "mount", "-b", dev, "--no-user-interaction"],
                               capture_output=True, text=True)
            mp = wait_until(mounted, 3) or None
            if not mp:
                fail("could not mount %s: %s" % (dev, (r.stderr or r.stdout).strip()))
        except OSError:
            fail("%s is not mounted and udisksctl is not installed. Mount it yourself, for example\n"
                 "  sudo mkdir -p /mnt/rp && sudo mount -o uid=$(id -u) %s /mnt/rp\n"
                 "then run this again." % (dev, dev))
    if not os.path.isfile(os.path.join(mp, "INFO_UF2.TXT")):
        fail("%s mounted on %s has no INFO_UF2.TXT: not a board in bootloader mode" % (dev, mp))
    return mp


def pico_ports():
    """Boards running firmware: /dev/ttyACM* ports of a USB device with the Raspberry Pi vendor ID (2E8A)."""
    ports = []
    for tty in sorted(glob.glob("/sys/class/tty/ttyACM*")):
        try:
            with open(os.path.join(os.path.realpath(os.path.join(tty, "device")), "..", "idVendor")) as f:
                if f.read().strip().lower() == "2e8a":
                    ports.append("/dev/" + os.path.basename(tty))
        except OSError:
            pass
    return ports


def reset_to_bootloader(port):
    """Opening the port at 1200 baud and dropping DTR makes the Arduino-Pico firmware restart into the
    USB bootloader. Returns False if the port can't be opened (permissions)."""
    try:
        fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    except PermissionError:
        print("No permission to open %s. Add yourself to the dialout group once:\n"
              "  sudo usermod -aG dialout $USER     (then log out and in again)" % port)
        return False
    except OSError as e:
        print("Could not open %s: %s" % (port, e))
        return False
    try:
        a = termios.tcgetattr(fd)
        a[4] = a[5] = termios.B1200
        a[2] |= termios.HUPCL
        termios.tcsetattr(fd, termios.TCSANOW, a)
        time.sleep(0.1)
        fcntl.ioctl(fd, termios.TIOCMBIC, struct.pack("I", termios.TIOCM_DTR))
        time.sleep(0.1)
    except OSError:
        pass  # the port often disappears under us as the board restarts: the drive check decides
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
    return True


# ---- main -----------------------------------------------------------------------------------------

def pick_file():
    files = sorted(glob.glob(os.path.join(HERE, "*.uf2")))
    if not files:
        fail("no .uf2 file in " + HERE)
    print("Firmware files:")
    for i, f in enumerate(files, 1):
        print("  %d. %s" % (i, os.path.basename(f)))
    n = input("Which one? (1-%d) " % len(files)).strip()
    if not n.isdigit() or not 1 <= int(n) <= len(files):
        fail("no file number '%s'" % n)
    return files[int(n) - 1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("uf2", nargs="?", help="the .uf2 to install (default: pick one from this folder)")
    ap.add_argument("--ip", help="RelayBox: IP address to write with the firmware")
    ap.add_argument("--mask", default="255.255.255.0", help="with --ip: subnet mask (default 255.255.255.0)")
    ap.add_argument("--gw", help="with --ip: gateway (default: the first address in the subnet)")
    ap.add_argument("--mac", default="auto", help="with --ip: MAC address, or auto (default: the box's own "
                                                  "unique 02:... address)")
    ap.add_argument("--save", metavar="FILE", help="write the image (with the settings) to FILE instead of "
                                                   "installing it")
    a = ap.parse_args()

    print("RelayBox / RelayBox Tester: install firmware over USB\n")
    path = a.uf2 or pick_file()
    leaf = os.path.basename(path)
    try:
        data = open(path, "rb").read()
        chip = uf2_chip(data)
    except (OSError, ValueError) as e:
        fail("%s: %s" % (leaf, e))
    want = CHIPS[chip]
    print("\nImage: %s\nFor:   %s, %s" % (leaf, want["board"], chip))

    settings = None
    can_set = chip == "RP2040" and settings_block(data) is not None
    if a.ip:
        if chip != "RP2040":
            fail("--ip and the other settings are for RelayBox images only")
        if not can_set:
            fail("%s can't carry network settings: that needs RelayBox firmware 2.0.2 or later. Flash it "
                 "without --ip, then set the address with relaybox.py ... set" % leaf)
        settings = settings_from_args(a)
        print(describe(settings))
    elif chip == "RP2040" and not can_set:
        print("\nThis firmware is older than 2.0.2, so it can't take network settings while flashing.")
        print("Set them afterwards with relaybox.py find / set (a new box starts on 192.168.0.250).")
    elif can_set and not a.save:
        print("\nThe box can get its IP address, subnet mask, gateway and MAC in the same step.")
        print("If you do, they replace the network settings stored on the box. Its relay states are kept.")
        print("If you do not, the box keeps its settings (a new box starts on 192.168.0.250).")
        while yes_no("Set them now?", False):
            settings = read_settings()
            if settings:
                break
    image = with_settings(data, settings) if settings else data

    if a.save:
        with open(a.save, "wb") as f:
            f.write(image)
        print("Wrote %s (%d blocks). Copy it onto the %s drive by hand." % (a.save, len(image) // 512,
                                                                           want["drive"]))
        return 0

    # ---- connect
    print()
    if chip == "RP2040":
        print("DISCONNECT THE RELAYBOX 5 V SUPPLY (J1) BEFORE CONNECTING USB.")
        print("J1 feeds the Pico board's USB power pin directly and would back-feed this PC's USB port.")
        print("Ethernet can stay connected.\n")
    input("Connect the board to this PC by USB, then press Enter ")

    # ---- bootloader mode
    wait_until(lambda: boot_drives() or pico_ports(), 5)
    drives = boot_drives()
    if not drives:
        ports = pico_ports()
        if len(ports) > 1:
            fail("more than one Raspberry Pi board is connected (%s). Connect only the one to flash."
                 % ", ".join(ports))
        if ports:
            print("Restarting the board on %s into its USB bootloader..." % ports[0])
            if reset_to_bootloader(ports[0]):
                drives = wait_until(boot_drives, 15)
        if not drives:
            print("\nThe board did not show up as a USB drive. Put it into bootloader mode by hand:")
            print("  unplug USB, hold the %s button, plug USB back in, then release the button." % want["button"])
            print("Waiting for the %s drive (up to 2 minutes, Ctrl+C to stop)..." % want["drive"])
            drives = wait_until(boot_drives, 120)
            if not drives:
                fail("no %s drive appeared" % want["drive"])
    if len(drives) > 1:
        fail("more than one board is in bootloader mode (%s). Connect only the one to flash."
             % ", ".join("%s %s" % (d, l) for d, l, _ in drives))
    dev, label, _ = drives[0]
    if label != want["drive"]:
        fail("the board on %s is a %s, but %s is for %s (%s). Nothing was written. Unplug USB to restart "
             "the board on its old firmware." % (dev, label, leaf, chip, want["board"]))
    mp = mount(dev)

    # ---- install
    if settings:
        print("Writing %s with the settings for %s to %s (%s)..." % (leaf, ip_text(settings["ip"]), mp, label))
    else:
        print("Writing %s to %s (%s)..." % (leaf, mp, label))
    copy_error = ""
    try:
        with open(os.path.join(mp, "firmware.uf2"), "wb") as f:
            f.write(image)
            f.flush()
            os.fsync(f.fileno())
    except OSError as e:
        copy_error = str(e)  # often the drive vanishing as the board restarts: the check below decides
    # The bootloader restarts the board as soon as it has the whole image, so the drive disappears.
    if not wait_until(lambda: all(d != dev for d, _, _ in boot_drives()), 30):
        fail("the %s drive is still there, so the board did not take the image. %s" % (label, copy_error))
    print("Installed. The board is restarting on the new firmware.")

    ports = wait_until(pico_ports, 15)
    if ports:
        print("The new firmware is running (USB serial port %s)." % ports[0])
    else:
        print("No USB serial port came back within 15 s. If the board does not work, run this again.")

    if chip == "RP2040":
        print("\nUNPLUG USB NOW, then reconnect the 5 V supply.")
        print("On USB alone the relay boards run from the PC, and restored relays can draw more than a USB "
              "port supplies.")
        if settings:
            print("The box starts on %s (MAC %s)." % (ip_text(settings["ip"]), mac_text(settings["mac"])))
        else:
            print("A new box answers on 192.168.0.250. A box that was already set up keeps its MAC, IP and relay "
                  "states.")
            print("To set or change them over Ethernet: python3 ../RelayBox/firmware/tools/relaybox.py find, "
                  "then ... set")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nStopped.")
        sys.exit(130)
