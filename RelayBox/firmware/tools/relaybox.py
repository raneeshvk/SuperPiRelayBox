#!/usr/bin/env python3
"""Find, configure, reboot and flash RelayBox units over Ethernet (firmware 2.x). Python 3 only, no packages.

  relaybox.py find                                   list every box on the network (broadcast)
  relaybox.py 10.1.20.10-40 version                  firmware version of each box (1.x boxes answer too)
  relaybox.py 10.1.20.31 info                        version, MAC, IP, mask, gateway, port, relay states
  relaybox.py 10.1.20.31 set ip=10.1.20.40 gw=10.1.20.1 mask=255.255.255.0
  relaybox.py 02:1A:2B:3C:4D:5E set ip=10.1.20.40    reach a box by MAC when its IP is unknown/unreachable
  relaybox.py 10.1.20.10-40 reboot                   relay states are saved first
  relaybox.py 10.1.20.10-40 flash firmware.bin       push new firmware, then check each box comes back on it
  relaybox.py 10.1.20.31 test                        click each relay in turn and check the box's answers
                                                     (after assembly); --on 1 if '1' energises a relay

Targets: one IP, a list a,b,c, a last-octet range a.b.c.x-y, or a MAC address (all but flash and test:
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


# ---- relay test (after assembly) --------------------------------------------------------------------

def board_channel(n):
    """Relay n (1-32) -> its relay module and channel, as wired (see the schematic's channel map)."""
    if n <= 8:
        return "K1 CH%d" % (9 - n)
    if n <= 16:
        return "K2 CH%d" % (n - 8)
    if n <= 24:
        return "K3 CH%d" % (25 - n)
    return "K4 CH%d" % (n - 24)


class RelayLink:
    """Relay commands to one box: XX0 / XX1 / XX2 (XX = relay - 1 in hex), answered with the pin level 0 or 1
    that the box reads back from its MCP23017 after switching."""

    def __init__(self, ip, port):
        self.addr = (ip, port)
        self.s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def ask(self, text, tries=3):
        for _ in range(tries):
            self.s.setblocking(False)
            try:
                while True:
                    self.s.recvfrom(1500)  # drop late answers to an earlier try
            except OSError:
                pass
            self.s.settimeout(0.5)
            self.s.sendto(text.encode(), self.addr)
            deadline = time.time() + 0.5
            try:
                while time.time() < deadline:
                    data, src = self.s.recvfrom(1500)
                    if src[0] == self.addr[0]:
                        return data.decode(errors="replace").strip()
            except OSError:
                continue
        return None

    def relay(self, n, action):
        r = self.ask("%02x%s" % (n - 1, action))
        return int(r) if r in ("0", "1") else None


def test(ip, port, on):
    off = "1" if on == "0" else "0"
    box = RelayLink(ip, port)
    info = box.ask("INFO")
    if not info:
        print("No reply from %s." % ip, file=sys.stderr)
        print(NO_REPLY_HINT, file=sys.stderr)
        return 1
    print(info)
    saved = [box.relay(n, "2") for n in range(1, 33)]
    if None in saved:
        print("Relays that did not answer a status request: "
              + " ".join("R%d" % (i + 1) for i, s in enumerate(saved) if s is None))
    print("'On' (energise) = command %s%s. If on this box '%s' is what clicks a relay, run again with --on %s."
          % (on, " (the relay modules are active-low)" if on == "0" else "", off, off))

    def show_status():
        states = [box.relay(n, "2") for n in range(1, 33)]
        for row in range(4):
            print("  " + "  ".join("R%-2d %-3s" % (n, {None: "?", int(on): "ON"}.get(states[n - 1], "off"))
                                   for n in range(row * 8 + 1, row * 8 + 9)))

    def switch(n, action):
        """Sends the command, returns a problem description or None."""
        r = box.relay(n, action)
        if r is None:
            return "no answer"
        if r != int(action):
            return "box read back %d after command %s" % (r, action)
        return None

    def all_off():
        bad = [n for n in range(1, 33) if switch(n, off)]
        if bad:
            print("Could not switch off: " + " ".join("R%d" % n for n in bad))

    def run(step):
        all_off()
        problems = {}
        print("Watch the relay modules: each relay is switched on, then off, one at a time.")
        for n in range(1, 33):
            label = "R%-2d (%s)" % (n, board_channel(n))
            p = switch(n, on)
            if step:
                v = input("%s on%s. Did it click and its LED light? (Y/n/q) "
                          % (label, " - " + p if p else "")).strip().lower()
            else:
                print("%s on%s" % (label, " - " + p if p else ""))
                time.sleep(0.8)
                v = ""
            p2 = switch(n, off)
            notes = [x for x in (p, p2 and "off: " + p2) if x]
            if v.startswith("n"):
                notes.append("not seen to switch")
            if notes:
                problems[n] = notes
            if v.startswith("q"):
                break
            if not step:
                time.sleep(0.2)
        print()
        if problems:
            print("PROBLEMS on %d relay(s):" % len(problems))
            for n, notes in problems.items():
                print("  R%-2d (%s): %s" % (n, board_channel(n), "; ".join(notes)))
        else:
            print("All relays answered as expected%s." % (" and were seen to switch" if step else ""))

    help_text = ("Commands:  s = step through R1-R32, you confirm each click   a = automatic run (about 1 s each)\n"
                 "           5 on / 5 off = one relay   off = all off   st = status   q = quit")
    print(help_text)
    try:
        while True:
            cmd = input("> ").strip().lower()
            m = re.fullmatch(r"(\d+)\s+(on|off)", cmd)
            if cmd in ("q", "quit", "exit"):
                break
            elif cmd == "s":
                run(step=True)
            elif cmd == "a":
                run(step=False)
            elif cmd == "off":
                all_off()
            elif cmd in ("st", "status"):
                show_status()
            elif m and 1 <= int(m.group(1)) <= 32:
                n = int(m.group(1))
                p = switch(n, on if m.group(2) == "on" else off)
                print("R%d (%s) %s%s" % (n, board_channel(n), m.group(2), " - " + p if p else ""))
            elif cmd:
                print(help_text)
    except (KeyboardInterrupt, EOFError):
        print()
    finally:
        print("Putting the relays back as they were...")
        for n in range(1, 33):
            if saved[n - 1] is not None:
                box.relay(n, str(saved[n - 1]))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="'find', or IP / list / range a.b.c.x-y / MAC")
    ap.add_argument("command", nargs="*", help="version | info | set key=value... | reboot | flash FILE | test")
    ap.add_argument("--port", type=int, default=8888, help="box port, UDP and TCP (default 8888)")
    ap.add_argument("--on", choices=("0", "1"), default="0",
                    help="test: the command that energises a relay (default 0: the relay modules are active-low)")
    a = ap.parse_args()

    if a.target == "find":
        return find(a.port)
    if a.target.lower() in ("version", "info", "set", "reboot", "flash", "test"):
        ap.error("put the box's IP (or MAC) first, e.g.: relaybox.py 192.168.10.100 %s   "
                 "(relaybox.py find lists the boxes)" % a.target.lower())
    if not a.command:
        ap.error("missing command")
    hosts = expand(a.target)
    by_mac = a.target if MAC_RE.match(a.target) else None
    cmd = a.command[0].lower()

    if cmd == "test":
        if by_mac or len(hosts) != 1:
            ap.error("usage: IP test   (one box, by IP address)")
        return test(hosts[0], a.port, a.on)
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
