#!/usr/bin/env python3
"""Publish relay box firmware to the OTA server directory.

Copies the firmware image to <outdir>/firmware-<version>.bin and writes
<outdir>/manifest.txt, which the relay boxes poll:

    version=1.1.0
    file=firmware-1.1.0.bin
    md5=...

Needs only Python 3 (no PlatformIO, no extra packages), so it runs on the
Linux or Windows OTA server:

    python3 publish.py /srv/relaybox --bin firmware.bin
    python3 publish.py C:\relaybox --bin firmware.bin --serve 8000

The version is read from inside the image. Without --bin, the image from
this project's .pio build folder is used (on the build machine).
Any static HTTP server (nginx, Apache, IIS, or --serve) can host outdir;
the boxes only do plain HTTP GETs.
"""
import argparse
import configparser
import hashlib
import http.server
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# main.cpp prints this banner at boot, so every image carries its version
VERSION_RE = re.compile(rb"Relay box firmware (\d+\.\d+\.\d+)")


def image_version(path):
    with open(path, "rb") as f:
        m = VERSION_RE.search(f.read())
    return m.group(1).decode() if m else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("outdir", help="directory served by the OTA web server")
    ap.add_argument("--bin", help="firmware image to publish (default: this project's .pio build)")
    ap.add_argument("--env", default="pico", help="PlatformIO environment when --bin is not given (default: pico)")
    ap.add_argument("--serve", type=int, metavar="PORT", help="serve outdir over HTTP on PORT after publishing")
    args = ap.parse_args()

    src = args.bin or os.path.join(ROOT, ".pio", "build", args.env, "firmware.bin")
    if not os.path.exists(src):
        sys.exit("%s not found%s" % (src, "" if args.bin else ", run `pio run` first or pass --bin"))
    if src.lower().endswith(".uf2"):
        sys.exit("pass the .bin image, not the .uf2 (the .uf2 is only for USB drag-and-drop)")

    version = image_version(src)
    if not version:
        sys.exit("%s does not look like relay box firmware (no version string inside)" % src)

    if not args.bin:
        ini = configparser.ConfigParser(interpolation=None)
        ini.read(os.path.join(ROOT, "platformio.ini"))
        wanted = ini.get("env:" + args.env, "custom_fw_version", fallback=None)
        if wanted and wanted != version:
            sys.exit("build is %s but platformio.ini says %s, rebuild with `pio run` first" % (version, wanted))

    os.makedirs(args.outdir, exist_ok=True)
    name = "firmware-%s.bin" % version
    dst = os.path.join(args.outdir, name)
    shutil.copyfile(src, dst)
    with open(dst, "rb") as f:
        md5 = hashlib.md5(f.read()).hexdigest()

    # Write the manifest last (atomically) so boxes never see it before the image exists
    manifest = os.path.join(args.outdir, "manifest.txt")
    with open(manifest + ".tmp", "w", newline="\n") as f:
        f.write("version=%s\nfile=%s\nmd5=%s\n" % (version, name, md5))
    os.replace(manifest + ".tmp", manifest)

    print("Published %s (%d bytes, md5 %s)" % (dst, os.path.getsize(dst), md5))
    print("Manifest:  %s" % manifest)

    if args.serve:
        os.chdir(args.outdir)
        print("Serving %s on port %d (Ctrl+C to stop)" % (os.getcwd(), args.serve))
        http.server.ThreadingHTTPServer(("", args.serve), http.server.SimpleHTTPRequestHandler).serve_forever()


if __name__ == "__main__":
    main()
