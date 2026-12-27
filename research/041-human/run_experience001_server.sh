#!/usr/bin/env bash
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
WEIGHTS="$ROOT/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
PREVIOUS="$ROOT/castle-sfguard002/20261227-151217-1494106"
SHOT="$ROOT/castle-safe_shot002/20261227-205842-1680044"
BASE="$ROOT/castle-experience001"
WORKERS=12;GENERATIONS=0
if (( $#>=1 ));then WORKERS="$1";fi
if (( $#>=2 ));then GENERATIONS="$2";fi
[[ "$WORKERS" =~ ^([1-9]|1[0-2])$ && "$GENERATIONS" =~ ^[0-9]+$ ]]
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
cd "$ROOT"
exec 9>"$ROOT/castle-dual042/campaign.lock";flock -n 9
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
unset CASTLE_RESEED CASTLE_RESEED_TURN CASTLE_RESEED_REQUEST PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
(cd "$RT/bin" && sha256sum -c SHA256SUMS)
git -C "$HERE" diff --quiet && git -C "$HERE" diff --cached --quiet
"$PY" -m py_compile "$HERE/experience001.py" "$HERE/experience001_worker.py" "$HERE/experience001_core.py" "$HERE/pack_experience001.py"
"$PY" "$HERE/test_experience001.py" -v
one_generation() (
    set -Eeuo pipefail
    STAMP="$(date +%Y%m%d-%H%M%S)-$$-$1"
    RUN="$BASE/$STAMP";LOG="$ROOT/logs/experience001-$STAMP.log";OUT="$ROOT/archives/experience001-$STAMP.tar.gz"
    collect() {
        local rc=$?
        trap - EXIT
        set +e
        "$PY" "$HERE/pack_experience001.py" "$RUN" "$LOG" "$OUT" "$rc"
        if [ "$?" -ne 0 ];then echo "Archive failed; preserved $RUN and $LOG";exit 1;fi
        gzip -t "$OUT" || exit 1
        if [ "$(stat -c %s "$OUT")" -gt 20971520 ];then
            split -b 20M -d -a 3 "$OUT" "$OUT.part-" || exit 1
            (cd "$(dirname "$OUT")" && FILE="$(basename "$OUT")" && sha256sum "$FILE" "$FILE".part-* > "$FILE.sha256") || exit 1
            echo "ARCHIVE: $OUT.part-* $OUT.sha256"
        else
            (cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256") || exit 1
            echo "ARCHIVE: $OUT $OUT.sha256"
        fi
        exit "$rc"
    }
    trap collect EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    "$PY" -u "$HERE/experience001.py" --runtime "$RT" --weights "$WEIGHTS" --previous "$PREVIOUS" --shot "$SHOT" --out "$RUN" --state "$BASE" --workers "$WORKERS" 2>&1 | tee "$LOG"
)
i=0
while [[ ! -e "$BASE/STOP" ]] && (( GENERATIONS==0 || i<GENERATIONS ));do
    i=$((i+1));one_generation "$i"
done
echo "Experience loop stopped. Persistent state: $BASE"
