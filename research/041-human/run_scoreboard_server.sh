#!/usr/bin/env bash
# Usage: run_scoreboard_server.sh [workers] [run directory to resume]
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
WEIGHTS="$ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
PREVIOUS="$ROOT/castle-human004/20261226-224506-1012207"
BASE="$ROOT/castle-scoreboard"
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
LOG="$ROOT/logs/scoreboard-$STAMP.log";OUT="$ROOT/archives/scoreboard-$STAMP.tar.gz"
echo "RUN DIRECTORY: $RUN"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    "$PY" "$HERE/pack_scoreboard.py" "$RUN" "$LOG" "$OUT"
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
    "$PY" -m py_compile "$HERE/scoreboard.py" "$HERE/pack_scoreboard.py" "$HERE/night056.py" "$HERE/night056_worker.py"
    for t in test_night056 test_scoreboard; do "$PY" "$HERE/$t.py" -v; done
    "$PY" -u "$HERE/scoreboard.py" --runtime "$RT" --weights "$WEIGHTS" --previous "$PREVIOUS" \
        --night-base "$ROOT/castle-night056" --out "$RUN" --workers "${1:-12}"
) 2>&1 | tee "$LOG"
