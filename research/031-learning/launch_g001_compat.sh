#!/usr/bin/env bash
# Run only on the primary PC. No sudo, no package installation or downgrade.
set -euo pipefail
ROOT="$(cd "$1" && pwd)"
DOCS="$(cd "$(dirname "$0")/../.." && pwd)"
CASE=B9
if [ "$#" -ge 2 ]; then CASE="$2"; fi
ORIG="$ROOT/trainer021/bin"
mkdir -p "$ROOT/g001-game/runtime"
echo "===== INSTALLED RUNTIME ====="
pacman -Q | grep -Ei '^onnxruntime' || true
NEEDED='VERS_1.29.0'
compatible() {
    [ -f "$1" ] && readelf -W --version-info "$1" 2>/dev/null | grep -F 'Name: VERS_1.29.0' >/dev/null &&
    readelf -W --dyn-syms "$1" 2>/dev/null | grep -E 'OrtGetApiBase@@VERS_1\.29\.0([[:space:]]|$)' >/dev/null
}
WORK="$(mktemp -d "$ROOT/g001-game/runtime/launch-XXXXXXXX")"
trap 'echo "Runtime diagnostic directory: $WORK"' EXIT
LIB=""
for candidate in \
    "$ORIG/libonnxruntime.so.1" \
    /usr/lib/libonnxruntime.so.1 \
    "$HOME/media_remote/usr/lib/libonnxruntime.so.1"
do
    if compatible "$candidate"; then LIB="$candidate"; break; fi
done
if [ -z "$LIB" ]; then
    echo "===== LOOKING IN LOCAL PACKAGE CACHE ====="
    shopt -s nullglob
    for pkg in /var/cache/pacman/pkg/onnxruntime*1.29.0*.pkg.tar.*; do
        [[ "$pkg" != *.sig && "$pkg" != *.part ]] || continue
        [ -f "$pkg" ] || continue
        PKGDIR="$(mktemp -d "$WORK/package-XXXXXXXX")"
        echo "Inspecting $pkg"
        bsdtar -xf "$pkg" -C "$PKGDIR" || continue
        if compatible "$PKGDIR/usr/lib/libonnxruntime.so.1"; then
            LIB="$PKGDIR/usr/lib/libonnxruntime.so.1"
            break
        fi
    done
fi
if [ -z "$LIB" ]; then
    echo "COMPATIBLE_ONNX_RUNTIME_NOT_FOUND: required $NEEDED"
    echo "No system libraries changed."
    exit 2
fi
echo "COMPATIBLE_RUNTIME $LIB"
BIN="$WORK/bin"
cp -a --reflink=auto "$ORIG" "$BIN"
cp -L --remove-destination "$LIB" "$BIN/libonnxruntime.so.1"
PROVIDER="$(dirname "$LIB")/libonnxruntime_providers_shared.so"
if [ -f "$PROVIDER" ]; then
    cp -L --remove-destination "$PROVIDER" "$BIN/libonnxruntime_providers_shared.so"
fi
compatible "$BIN/libonnxruntime.so.1"
sha256sum "$BIN/libonnxruntime.so.1"
echo "===== PRIVATE BINARY PREFLIGHT ====="
(
    cd "$BIN"
    export LD_LIBRARY_PATH="$BIN:$BIN/AI"
    ldd ./vcmiclient
    ./vcmiclient --version
) 2>&1 | tee "$WORK/loader.log"
echo "G001_RUNTIME_PREFLIGHT_PASS"
python3 -u "$DOCS/research/031-learning/play_g001.py" \
    --root "$ROOT" --case "$CASE" --bin-dir "$BIN"
