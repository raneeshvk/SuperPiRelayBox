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
import select
import socket
import struct
import subprocess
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


def local_ipv4():
    """This PC's IPv4 addresses (one per network interface), without extra packages."""
    ips = set()
    for cmd, pat in ((["ip", "-4", "-o", "addr"], r"inet (\d+\.\d+\.\d+\.\d+)"),
                     (["ifconfig"], r"inet (?:addr:)?(\d+\.\d+\.\d+\.\d+)")):
        try:
            ips |= set(re.findall(pat, subprocess.run(cmd, capture_output=True, text=True).stdout))
        except OSError:
            pass
    try:
        ips |= set(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


class Udp:
    """Unicast goes out the normal route. Broadcast goes out of EVERY network interface: on a PC with two
    connections (office LAN + relay-box network) the OS would otherwise send it out of the default one
    only. Replies are read from all sockets."""

    def __init__(self, port):
        self.port = port
        self.rx = self._sock("", 0)
        self.tx = []
        for ip in local_ipv4():
            try:
                self.tx.append(self._sock(ip, self.rx.getsockname()[1]))
            except OSError:
                pass

    @staticmethod
    def _sock(ip, p):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.bind((ip, p))
        return s

    def send(self, text, host):
        self.rx.sendto(text.encode(), (host, self.port))

    def broadcast(self, text):
        for s in self.tx or [self.rx]:
            try:
                s.sendto(text.encode(), ("255.255.255.255", self.port))
            except OSError:
                pass  # an interface that is down

    def replies(self, timeout):
        """Yield (ip, text) until timeout."""
        deadline = time.time() + timeout
        socks = [self.rx] + self.tx
        while True:
            left = deadline - time.time()
            if left <= 0:
                return
            ready, _, _ = select.select(socks, [], [], left)
            for s in ready:
                try:
                    data, (ip, _) = s.recvfrom(1500)
                except OSError:
                    continue
                yield ip, data.decode(errors="replace").strip()


def exchange(hosts, text, port, timeout=2.0, by_mac=None):
    """Send text to each host (or broadcast it to one MAC) and collect one reply per box."""
    u = Udp(port)
    if by_mac:
        u.broadcast("%s to=%s" % (text, by_mac))
    else:
        for h in hosts:
            u.send(text, h)
    expected = 1 if by_mac else len(hosts)
    replies = {}
    for ip, line in u.replies(timeout):
        replies.setdefault(by_mac or ip, line)
        if len(replies) >= expected:
            break
    return replies


def find(port, timeout=2.0):
    u = Udp(port)
    u.broadcast("FIND")
    seen = []
    for _, line in u.replies(timeout):
        if line.startswith("RelayBox") and line not in seen:
            seen.append(line)
            print(line)
    if not seen:
        print("No boxes answered (firmware 2.x, same network segment, UDP %d allowed?)" % port, file=sys.stderr)
        return 1
    return 0


NO_REPLY_HINT = ("  Check that this PC has an address in the box's subnet on the network port the box is\n"
                 "  plugged into, e.g. 192.168.0.1/24 (not /32): `relaybox.py find` shows each box's IP and mask.")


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
            r = "ERR %s (is this PC on the box's subnet? see `relaybox.py find`)" % e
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
        print(NO_REPLY_HINT, file=sys.stderr)
        return 1
    return 0 if all(not r.startswith("ERR") for r in replies.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
