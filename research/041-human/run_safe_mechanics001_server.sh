#!/usr/bin/env bash
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
WEIGHTS="$ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
PREVIOUS="$ROOT/castle-sfguard002/20261227-151217-1494106"
BASE="$ROOT/castle-safe-mechanics001"
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="${2:-$BASE/$STAMP}"
case "$RUN" in "$BASE/"*) ;; *) echo "Invalid resume directory";exit 2;; esac
mkdir -p "$RUN"
git -C "$HERE" diff --quiet && git -C "$HERE" diff --cached --quiet
CODE="$(git -C "$HERE" rev-parse HEAD)"
if [ -e "$RUN/code-ref.txt" ];then
    test "$(cat "$RUN/code-ref.txt")" = "$CODE"
else
    printf '%s\n' "$CODE" > "$RUN/code-ref.txt"
fi
LOG="$ROOT/logs/safe-mechanics001-$STAMP.log";OUT="$ROOT/archives/safe-mechanics001-$STAMP.tar.gz"
EXTRA=()

echo "RUN DIRECTORY: $RUN"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    "$PY" "$HERE/pack_safe_mechanics001.py" "$RUN" "$LOG" "$OUT" "$rc"
    if [ "$?" -ne 0 ];then echo "Archive failed; preserved $RUN and $LOG";exit 1;fi
    gzip -t "$OUT" || exit 1
    ls -lh "$OUT";sha256sum "$OUT"
    if [ "$(stat -c %s "$OUT")" -gt 20971520 ];then
        split -b 20M -d -a 3 "$OUT" "$OUT.part-" || exit 1
        (cd "$(dirname "$OUT")" && FILE="$(basename "$OUT")" && sha256sum "$FILE" "$FILE".part-* > "$FILE.sha256") || exit 1
        ls -lh "$OUT".part-* "$OUT.sha256"
        echo "SEND ALL PARTS AND CHECKSUM: $OUT.part-* $OUT.sha256"
    else
        echo "SEND THIS FILE: $OUT"
    fi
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
    "$PY" -m py_compile "$HERE/safe_mechanics001.py" "$HERE/safe_mechanics001_worker.py" "$HERE/safe_mechanics001_policy.py" "$HERE/safe_mechanics001_guard.py" "$HERE/pack_safe_mechanics001.py"
    "$PY" "$HERE/test_night056.py" -v
    "$PY" "$HERE/test_sfguard002.py" -v
    "$PY" "$HERE/test_safe_mechanics001.py" -v
    "$PY" -u "$HERE/safe_mechanics001.py" --runtime "$RT" --weights "$WEIGHTS" --previous "$PREVIOUS" --out "$RUN" --workers "${1:-12}"
) 2>&1 | tee "$LOG"
