#!/usr/bin/env bash
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
REVIEW="$ROOT/programs/qwen050-gate-00660ae-docs"
LAB="$ROOT/programs/vcmi-gym053-20261225-153210-219748"
GATE="$ROOT/data/factions/castle/qwen050/gym053-r2-20261225-155940-227700/reseed-check.json"
BASE="$ROOT/data/factions/castle/opening001"
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$BASE/$STAMP";LOG="$ROOT/logs/opening001-$STAMP.log";OUT="$ROOT/archives/opening001-$STAMP.tar.gz"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    "$PY" "$HERE/pack_opening001.py" "$RUN" "$LOG" "$OUT" "$rc"
    if [ "$?" -ne 0 ];then echo "Archive failed; preserve $RUN and $LOG";exit 1;fi
    gzip -t "$OUT" || exit 1
    ls -lh "$OUT";sha256sum "$OUT";echo "SEND THIS FILE: $OUT"
    exit "$rc"
}
trap collect EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(
    set -Eeuo pipefail
    cd "$ROOT"
    exec 9>"$BASE/campaign.lock";flock -n 9
    free -h;df -h "$ROOT"
    export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
    unset CASTLE_RESEED CASTLE_RESEED_TURN CASTLE_RESEED_REQUEST PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
    "$PY" -m py_compile "$HERE/opening001.py" "$HERE/opening001_worker.py" "$HERE/opening001_native.py" "$HERE/pack_opening001.py"
    "$PY" "$HERE/test_opening001.py" -v
    "$PY" -u "$HERE/opening001.py" --root "$ROOT" --review "$REVIEW" --lab "$LAB" --gate "$GATE" --out "$RUN" --workers "${1:-8}"
) 2>&1 | tee "$LOG"
