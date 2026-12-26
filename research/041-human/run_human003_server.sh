#!/usr/bin/env bash
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
WEIGHTS="$ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
SOURCE="$ROOT/archives/checkpoint049-r30.2-RANGED-H1-20261226-212208-48257.tar.gz"
PREVIOUS="$ROOT/castle-human002/20261226-220056-989372"
BASE="$ROOT/castle-human003"
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$BASE/$STAMP";LOG="$ROOT/logs/human003-$STAMP.log";OUT="$ROOT/archives/human003-$STAMP.tar.gz"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    "$PY" "$HERE/pack_snapshot001.py" "$RUN" "$LOG" "$OUT" "$rc"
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
    "$PY" -m py_compile "$HERE/human003.py" "$HERE/human003_worker.py" "$HERE/human003_policy.py" "$HERE/pack_snapshot001.py"
    for t in snapshot001 snapshot002 snapshot003 ranged001 ranged002 ranged003 ranged004 ranged005 ranged006 ranged007; do
        "$PY" "$HERE/test_$t.py" -v
    done
    printf "%s  %s\n" b28ccd3a6310e5c6c9e9966ad39ae72b0542792b0c9841672e461198efe282f4 "$SOURCE" | sha256sum -c -
    "$PY" "$HERE/test_human002.py" "$SOURCE"
    "$PY" "$HERE/test_human003.py" -v
    "$PY" -u "$HERE/human003.py" --runtime "$RT" --weights "$WEIGHTS" --archive "$SOURCE" --previous "$PREVIOUS" --out "$RUN" --workers "${1:-12}"
) 2>&1 | tee "$LOG"
