#!/bin/sh
# Build a firmware release and copy it into this folder under a versioned name.
#
#   ./make_release.sh relaybox     -> RelayBox-<version>.bin and .uf2
#   ./make_release.sh tester       -> RelayBoxTester-<version>.uf2
#
# The version comes from custom_fw_version in the project's platformio.ini: bump it before releasing.
# An existing release is never overwritten, and the source must be committed (so each file matches a
# commit). SHA256SUMS is rewritten for every file here.
set -e
cd "$(dirname "$0")"
case "$1" in
    relaybox) proj=../RelayBox/firmware;       name=RelayBox;       env=pico;      files="bin uf2" ;;
    tester)   proj=../RelayBoxTester/firmware; name=RelayBoxTester; env=rp2350eth; files="uf2" ;;
    *) echo "usage: $0 relaybox|tester" >&2; exit 2 ;;
esac
PIO=$(command -v pio || echo "$HOME/.platformio/penv/bin/pio")
[ -x "$PIO" ] || { echo "PlatformIO not found (pio or ~/.platformio/penv/bin/pio)" >&2; exit 1; }

version=$(sed -n 's/^custom_fw_version *= *//p' "$proj/platformio.ini")
[ -n "$version" ] || { echo "no custom_fw_version in $proj/platformio.ini" >&2; exit 1; }
for ext in $files; do
    [ ! -e "$name-$version.$ext" ] || { echo "$name-$version.$ext already exists: bump custom_fw_version" >&2; exit 1; }
done
[ -z "$(git status --porcelain -- "$proj")" ] || { echo "$proj has uncommitted changes: commit them first" >&2; exit 1; }

(cd "$proj" && "$PIO" run -t clean >/dev/null && "$PIO" run >/dev/null)
for ext in $files; do
    cp "$proj/.pio/build/$env/firmware.$ext" "$name-$version.$ext"
    echo "$name-$version.$ext"
done
sha256sum $(ls *.bin *.uf2 2>/dev/null) > SHA256SUMS
echo "built from $(git rev-parse --short HEAD); add the release to README.md, then commit"
