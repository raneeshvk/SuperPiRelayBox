#!/usr/bin/env python3
"""Find, configure, reboot and flash RelayBox units over Ethernet (firmware 2.x). Python 3 only, no packages.

  relaybox.py find                                   list every box on the network (broadcast)
  relaybox.py 10.1.20.10-40 version                  firmware version of each box (1.x boxes answer too)
  relaybox.py 10.1.20.31 info                        version, MAC, IP, mask, gateway, port, relay states
  relaybox.py 10.1.20.31 set ip=10.1.20.40 gw=10.1.20.1 mask=255.255.255.0
  relaybox.py 02:1A:2B:3C:4D:5E set ip=10.1.20.40    reach a box by MAC when its IP is unknown/unreachable
  relaybox.py 10.1.20.10-40 reboot                   relay states are saved first
  relaybox.py 10.1.20.10-40 flash firmware.bin       push new firmware, then check each box comes back on it

Targets: one IP, a list a,b,c, a last-octet range a.b.c.x-y, or a MAC address (all but flash:
the command is broadcast and only that box acts). set takes ip=, mask=, gw=, mac=, port=; the box saves
them and restarts.
"""
import argparse
import hashlib
import ipaddress
import re
import socket
import struct
import sys
import time

MARKER = b"#RelayBoxFirmware!"
MAC_RE = re.compile(r"^[0-9a-fA-F]{2}([:-]?[0-9a-fA-F]{2}){5}$")


def expand(targets):
    if MAC_RE.match(targets):
        return [targets]
    out = []
    for t in targets.split(","):
        if "-" in t:
            base, last = t.rsplit("-", 1)
            prefix, first = base.rsplit(".", 1)
            out += ["%s.%d" % (prefix, i) for i in range(int(first), int(last) + 1)]
        else:
            out.append(t)
    for ip in out:
        ipaddress.IPv4Address(ip)  # validate
    return out


def udp_socket():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.bind(("", 0))
    return s


def exchange(hosts, text, port, timeout=2.0, by_mac=None):
    """Send text to each host (or broadcast it to one MAC) and collect one reply per box."""
    s = udp_socket()
    if by_mac:
        s.sendto(("%s to=%s" % (text, by_mac)).encode(), ("255.255.255.255", port))
        expected = 1
    else:
        for h in hosts:
            s.sendto(text.encode(), (h, port))
        expected = len(hosts)
    replies = {}
    deadline = time.time() + timeout
    while len(replies) < expected and time.time() < deadline:
        s.settimeout(max(0.05, deadline - time.time()))
        try:
            data, (ip, _) = s.recvfrom(1500)
        except socket.timeout:
            break
        key = by_mac or ip
        replies.setdefault(key, data.decode(errors="replace").strip())
    return replies


def find(port, timeout=2.0):
    s = udp_socket()
    s.sendto(b"FIND", ("255.255.255.255", port))
    seen = []
    deadline = time.time() + timeout
    while time.time() < deadline:
        s.settimeout(max(0.05, deadline - time.time()))
        try:
            data, _ = s.recvfrom(1500)
        except socket.timeout:
            break
        line = data.decode(errors="replace").strip()
        if line.startswith("RelayBox") and line not in seen:
            seen.append(line)
            print(line)
    if not seen:
        print("No boxes answered (firmware 2.x, same network segment, UDP %d allowed?)" % port, file=sys.stderr)
        return 1
    return 0


def version_of(info_line):
    m = re.match(r"RelayBox (\S+)", info_line or "")
    return m.group(1) if m else None


def check_image(data):
    """The same checks the box makes, done before anything is sent. Returns the image's version."""
    sp, pc = struct.unpack_from("<II", data, 256) if len(data) >= 264 else (0, 0)
    if not (0x20000000 <= sp <= 0x20042000 and pc & 1 and 0x10000100 <= pc < 0x11000000):
        sys.exit("not an RP2040 firmware image (use .pio/build/pico/firmware.bin)")
    i = data.find(MARKER)
    if i < 0:
        sys.exit("not RelayBox firmware 2.x (no %s marker)" % MARKER.decode())
    return data[i + len(MARKER):data.index(b"\0", i)].decode()


def push(ip, port, data, md5):
    with socket.create_connection((ip, port), timeout=10) as c:
        c.sendall(b"FLASH %d %s\n" % (len(data), md5.encode()))
        c.sendall(data)
        c.settimeout(60)  # the box writes the image to flash before it answers
        reply = b""
        while not reply.endswith(b"\n"):
            chunk = c.recv(256)
            if not chunk:
                break
            reply += chunk
    return reply.decode(errors="replace").strip() or "no reply"


def flash(hosts, port, path):
    data = open(path, "rb").read()
    version = check_image(data)
    md5 = hashlib.md5(data).hexdigest()
    print("%s: RelayBox %s, %d bytes, md5 %s" % (path, version, len(data), md5))
    staged, failed = [], []
    for h in hosts:
        try:
            r = push(h, port, data, md5)
        except OSError as e:
            r = "ERR %s" % e
        print("%-15s %s" % (h, r))
        (staged if r == "OK" else failed).append(h)
    if staged:
        print("Waiting for %d box(es) to install and restart..." % len(staged))
        pending = set(staged)
        deadline = time.time() + 90
        while pending and time.time() < deadline:
            time.sleep(2)
            for ip, line in exchange(sorted(pending), "INFO", port, timeout=1.0).items():
                if version_of(line) == version:
                    print("%-15s running %s" % (ip, version))
                    pending.discard(ip)
        for ip in sorted(pending):
            print("%-15s did not come back on %s within 90 s" % (ip, version))
        failed += sorted(pending)
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="'find', or IP / list / range a.b.c.x-y / MAC")
    ap.add_argument("command", nargs="*", help="version | info | set key=value... | reboot | flash FILE")
    ap.add_argument("--port", type=int, default=8888, help="box port, UDP and TCP (default 8888)")
    a = ap.parse_args()

    if a.target == "find":
        return find(a.port)
    if not a.command:
        ap.error("missing command")
    hosts = expand(a.target)
    by_mac = a.target if MAC_RE.match(a.target) else None
    cmd = a.command[0].lower()

    if cmd == "flash":
        if by_mac or len(a.command) != 2:
            ap.error("usage: TARGETS flash FILE   (targets must be IP addresses)")
        return flash(hosts, a.port, a.command[1])
    if cmd == "version":
        text = "VERSION"
    elif cmd == "info":
        text = "INFO"
    elif cmd == "reboot":
        text = "REBOOT"
    elif cmd == "set":
        if len(hosts) != 1 or len(a.command) < 2:
            ap.error("usage: TARGET set key=value ...   (one box at a time)")
        text = "SET " + " ".join(a.command[1:])
    else:
        ap.error("unknown command %r" % cmd)

    replies = exchange(hosts, text, a.port, by_mac=by_mac)
    for h in hosts:
        if h in replies:
            print(("%-15s %s" % (h, replies[h])) if len(hosts) > 1 else replies[h])
    missing = [h for h in hosts if h not in replies]
    if missing:
        print("No reply from: " + ", ".join(missing), file=sys.stderr)
        return 1
    return 0 if all(not r.startswith("ERR") for r in replies.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
