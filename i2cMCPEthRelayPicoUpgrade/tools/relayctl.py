#!/usr/bin/env python3
"""Send text commands to one or more relay boxes over UDP.

Examples:
    relayctl.py 192.168.0.10 SHOW
    relayctl.py 192.168.0.10-25 VERSION
    relayctl.py 192.168.0.10-25 SET OTAURL http://192.168.0.5:8000/manifest.txt
    relayctl.py 192.168.0.10-25 SAVE
    relayctl.py 192.168.0.10-25 OTA CHECK      # upgrade every box that is behind

Boxes are addressed as single IPs, comma lists, or a last-octet range (a.b.c.x-y).
"""
import argparse
import ipaddress
import socket
import sys
import time


def expand(targets):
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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("targets", help="IP, list a,b,c or range a.b.c.x-y")
    ap.add_argument("command", nargs="+", help="command text, e.g. SHOW or OTA CHECK")
    ap.add_argument("--port", type=int, default=8888, help="UDP port (default 8888)")
    ap.add_argument("--timeout", type=float, help="seconds to wait for replies (default 3, 120 for OTA)")
    args = ap.parse_args()

    cmd = " ".join(args.command)
    is_ota = cmd.upper().startswith("OTA")
    timeout = args.timeout or (120 if is_ota else 3)
    hosts = expand(args.targets)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("", 0))
    for h in hosts:
        sock.sendto((cmd + "\n").encode(), (h, args.port))
        if is_ota:
            time.sleep(0.2)  # spread the downloads a little

    # OTA sends two replies per box: "OK OTA started" and later the result
    expected = len(hosts) * (2 if is_ota else 1)
    replies = {h: [] for h in hosts}
    got = 0
    deadline = time.time() + timeout
    while got < expected and time.time() < deadline:
        sock.settimeout(max(0.1, deadline - time.time()))
        try:
            data, (ip, _) = sock.recvfrom(4096)
        except socket.timeout:
            break
        text = data.decode(errors="replace").rstrip()
        replies.setdefault(ip, []).append(text)
        got += 1
        if is_ota or len(hosts) > 1:
            print("%-15s %s" % (ip, text.replace("\n", "\n" + " " * 16)))
        else:
            print(text)

    missing = [h for h, r in replies.items() if not r]
    if missing:
        print("No reply from: " + ", ".join(missing), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
