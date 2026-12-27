#!/usr/bin/env bash
# usage: run_midbranch001_server.sh [workers=12] [seeds=2] [max_round=2] [alternatives=3]
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
WEIGHTS="$ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
SOURCE="$ROOT/castle-sfguard002/20261227-151217-1494106"
BASE="$ROOT/castle-midbranch001"
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$BASE/$STAMP"
LOG="$ROOT/logs/midbranch001-$STAMP.log"
OUT="$ROOT/archives/midbranch001-$STAMP.tar.gz"
git -C "$HERE" diff --quiet && git -C "$HERE" diff --cached --quiet
(
    set -Eeuo pipefail
    cd "$ROOT"
    exec 9>"$ROOT/castle-dual042/campaign.lock"; flock -n 9
    export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
    unset CASTLE_RESEED CASTLE_RESEED_TURN CASTLE_RESEED_REQUEST PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
    (cd "$RT/bin" && sha256sum -c SHA256SUMS)
    "$PY" "$HERE/test_midbranch001.py" -v
    "$PY" -u "$HERE/midbranch001.py" --runtime "$RT" --weights "$WEIGHTS" --source "$SOURCE" \
        --out "$RUN" --archive "$OUT" --workers "${1:-12}" --seeds "${2:-2}" \
        --max-round "${3:-2}" --alternatives "${4:-3}"
) 2>&1 | tee "$LOG" || echo "FAILED, see $LOG"
if [ -f "$OUT" ]; then
    ls -lh "$OUT"; sha256sum "$OUT"
    if [ "$(stat -c %s "$OUT")" -gt 20971520 ]; then
        split -b 20M -d -a 3 "$OUT" "$OUT.part-"
        (cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")" "$(basename "$OUT")".part-* > "$(basename "$OUT").sha256")
        echo "SEND ALL PARTS AND CHECKSUM: $OUT.part-* $OUT.sha256"
    else
        echo "SEND THIS FILE: $OUT"
    fi
    echo "SEND ALSO THE LOG: $LOG"
fi
