#!/usr/bin/env bash
# 026DE: 100 sequential paired trials, retain validated worker.
set -euo pipefail
test "$#" -eq 1
ROOT="$(realpath -e "$1")"
LAB="$ROOT/programs/vcmi-gym026"
GYM="$LAB/src"
BIN="$GYM/vcmi/rel/bin"
PY="$LAB/venv313/bin/python"
SELF="$(cd "$(dirname "$0")" && pwd)"
CONTROL="$ROOT/data/gym026/026C1-y5RdBRZ6/results/run-01/battle"
BATCH="$SELF/batch-pilot.py"
test -x "$PY"
test "$(git -C "$GYM" rev-parse HEAD)" = 9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b
test "$(git -C "$GYM/vcmi" rev-parse HEAD)" = d5b2e438f2096acf8d9a23002c5e41459c1419ad
test -f "$BIN/libmlclient.so"
test -f "$BIN/data/Maps/gym/ml-mini.vmap"
test -f "$BIN/data/Data/H3bitmap.lod"
exec 9>"$LAB/026C.lock"
flock -n 9 || { echo "Another 026C run is active"; exit 23; }
ulimit -c 0
export LD_LIBRARY_PATH="$BIN" PYTHONNOUSERSITE=1 PYTHONPATH="$GYM"
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
unset PYTHONHOME VCMIGYM_DEBUG
RUN="$(mktemp -d "$ROOT/data/gym026/026DE-XXXXXXXX")"
echo "RUN_DIR=$RUN"
"$PY" -m py_compile "$SELF/smoke-process.py" "$BATCH"
cd "$GYM"
set +e
"$PY" -u "$BATCH" --out "$RUN/results" --control "$CONTROL"
rc=$?
set -e
echo "=== Report archive ==="
mkdir -p "$ROOT/archives"
ARCHIVE="$ROOT/archives/vcmi-026DE-$(basename "$RUN").tar.gz"
if [[ "$rc" -eq 0 && ! -s "$RUN/results/summary.json" ]]; then
    echo "Missing summary after successful exit" >&2
    rc=24
fi
printf "batch_exit=%s\nrunner=batch-pilot.py\n" "$rc" > "$RUN/launch-status.txt"
if [[ -d "$RUN/results" ]]; then
    tar -czf "$ARCHIVE" -C "$RUN" launch-status.txt results
else
    echo "No results directory; archiving launch status only" >&2
    tar -czf "$ARCHIVE" -C "$RUN" launch-status.txt
fi
sha256sum "$ARCHIVE"
echo "REPORT_ARCHIVE=$ARCHIVE"
echo "RESULT batch_pilot_exit=$rc"
exit "$rc"
