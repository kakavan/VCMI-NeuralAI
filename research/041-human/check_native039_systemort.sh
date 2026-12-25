#!/usr/bin/env bash
# Check the actual loader resolution of the server-built engine.
set -euo pipefail
BIN="$1"
LIBPATH="$2"
OUT="$3"
mkdir -p "$OUT"
for f in vcmiclient vcmiserver; do
    LD_LIBRARY_PATH="$LIBPATH" ldd "$BIN/$f" 2>&1 | tee "$OUT/$f.ldd"
    if grep -F 'not found' "$OUT/$f.ldd";then exit 1;fi
    grep -F "libvcmi.so => $BIN/libvcmi.so " "$OUT/$f.ldd"
    ort="$(awk '$1 ~ /^libonnxruntime[.]so([.]|$)/ && $2=="=>" {print $3}' "$OUT/$f.ldd")"
    test -n "$ort"
    actual="$(realpath -e "$ort")"
    case "$actual" in /usr/lib/libonnxruntime.so*) ;; *) echo "Unexpected ONNX Runtime: $actual";exit 1;; esac
    echo "SERVER_ORT_RESOLVED $f $actual"
done
