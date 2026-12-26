#!/usr/bin/env bash
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
WEIGHTS="$ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
SOURCE="$ROOT/castle-snapshot001/20261226-151502-789587"
APPROVED="$ROOT/castle-snapshot003/20261226-154739-806954"
BASE="$ROOT/castle-native-research-r1"
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$BASE/$STAMP";LOG="$ROOT/logs/native-research-r1-$STAMP.log";OUT="$ROOT/archives/native-research-r1-$STAMP.tar.gz"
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
    "$PY" -m py_compile "$HERE/native_research_r1.py" "$HERE/snapshot001_worker.py" "$HERE/native_branch003.py" "$HERE/pack_snapshot001.py"
    "$PY" "$HERE/test_snapshot001.py" -v
    "$PY" "$HERE/test_snapshot002.py" -v
    "$PY" "$HERE/test_snapshot003.py" -v
    "$PY" "$HERE/test_native_research_r1.py" -v
    "$PY" -u "$HERE/native_research_r1.py" --runtime "$RT" --weights "$WEIGHTS" --source "$SOURCE" --approved "$APPROVED" --out "$RUN" --workers "${1:-12}"
) 2>&1 | tee "$LOG"
