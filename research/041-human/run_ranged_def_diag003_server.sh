#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
SRC="$ROOT/castle-sfguard002/20261227-151217-1494106"
mkdir -p "$ROOT/archives"
OUT="$ROOT/archives/ranged-def-diag003-$(date +%Y%m%d-%H%M%S)-$$.tar.gz"
# Read-only; no engine or campaign lock. Source completed and immutable.
"$PY" "$HERE/test_ranged_def_diag003.py" -v
rc=0
"$PY" -u "$HERE/ranged_def_diag003.py" --source "$SRC" --out "$OUT" || rc=$?
if [ ! -f "$OUT" ];then echo "No archive; check error above";exit 1;fi
gzip -t "$OUT"
ls -lh "$OUT";sha256sum "$OUT"
if [ "$(stat -c %s "$OUT")" -gt 20971520 ];then
    split -b 20M -d -a 3 "$OUT" "$OUT.part-"
    (cd "$(dirname "$OUT")" && FILE="$(basename "$OUT")" && sha256sum "$FILE" "$FILE".part-* > "$FILE.sha256")
    ls -lh "$OUT".part-* "$OUT.sha256"
    echo "SEND ALL PARTS AND CHECKSUM: $OUT.part-* $OUT.sha256"
else
    echo "SEND THIS FILE: $OUT"
fi
exit "$rc"
