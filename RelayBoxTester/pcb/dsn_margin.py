#!/usr/bin/env python3
"""Add a +10 um margin to every clearance in a Specctra DSN before Freerouting sees it.

Freerouting works in whole DSN units and rounds, so a track it places exactly at the clearance can come
back from the session a hair too close for KiCad's DRC. The margin removes those false violations.

  python3 dsn_margin.py board.dsn
"""
import re
import sys

path = sys.argv[1]
s = open(path).read()
s = re.sub(r"\(clearance (\d+)\)", lambda m: f"(clearance {int(m.group(1)) + 10})" if int(m.group(1)) >= 100 else m.group(0), s)
open(path, "w").write(s)
print("DSN: clearance margin added")
