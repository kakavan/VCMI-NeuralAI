#!/usr/bin/env bash
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
WEIGHTS="$ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
APPROVED="$ROOT/castle-ranged002/20261226-171418-856008"
BASE="$ROOT/castle-ranged003"
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$BASE/$STAMP";LOG="$ROOT/logs/ranged003-$STAMP.log";OUT="$ROOT/archives/ranged003-$STAMP.tar.gz"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    "$PY" "$HERE/pack_snapshot001.py" "$RUN" "$LOG" "$OUT" "$rc"
    if [ "$?" -ne 0 ];then echo "Archive failed; preserved $RUN and $LOG";exit 1;fi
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
    exec 9>"$ROOT/castle-dual042/campaign.lock";flock -n 9
    free -h;df -h "$ROOT"
    export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
    unset CASTLE_RESEED CASTLE_RESEED_TURN CASTLE_RESEED_REQUEST PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
    (cd "$RT/bin" && sha256sum -c SHA256SUMS)
    "$PY" -m py_compile "$HERE/ranged003.py" "$HERE/ranged003_worker.py" "$HERE/ranged003_study.py" "$HERE/pack_snapshot001.py"
    "$PY" "$HERE/test_snapshot001.py" -v
    "$PY" "$HERE/test_snapshot002.py" -v
    "$PY" "$HERE/test_snapshot003.py" -v
    "$PY" "$HERE/test_ranged001.py" -v
    "$PY" "$HERE/test_ranged002.py" -v
    "$PY" "$HERE/test_ranged003.py" -v
    "$PY" -u "$HERE/ranged003.py" --runtime "$RT" --weights "$WEIGHTS" --approved "$APPROVED" --out "$RUN" --workers "${1:-12}"
) 2>&1 | tee "$LOG"
