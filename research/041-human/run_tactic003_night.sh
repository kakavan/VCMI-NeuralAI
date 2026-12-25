#!/usr/bin/env bash
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
REVIEW="$ROOT/programs/qwen050-gate-00660ae-docs"
LAB="$ROOT/programs/vcmi-gym053-20261225-153210-219748"
GATE="$ROOT/data/factions/castle/qwen050/gym053-r2-20261225-155940-227700/reseed-check.json"
BASE="$ROOT/data/factions/castle/tactic003"
MODEL="/mnt/pci1_hp/Projects/LocalAIResearch/models/Qwen4-35B-A3B/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf"
LLAMA="$HOME/Projects/LocalAIResearch/llama.cpp/build-cpu/bin/llama-server"
HOURS=8;SERIES=1
if [ "$#" -ge 1 ];then HOURS="$1";fi
if [ "$#" -ge 2 ];then SERIES="$2";fi
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$BASE/$STAMP";LOG="$ROOT/logs/tactic003-night-$STAMP.log";OUT="$ROOT/archives/tactic003-night-$STAMP.tar.gz"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    "$PY" "$HERE/pack_tactic003.py" "$RUN" "$LOG" "$OUT" "$rc"
    if [ "$?" -ne 0 ];then echo "Compact pack failed; preserve $RUN and $LOG";exit 1;fi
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
    test -d "$REVIEW";test -d "$LAB";test -f "$GATE"
    export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
    unset CASTLE_RESEED CASTLE_RESEED_TURN CASTLE_RESEED_REQUEST PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
    "$PY" -m py_compile "$HERE/tactic003.py" "$HERE/tactic003_worker.py" "$HERE/pack_tactic003.py"
    "$PY" "$HERE/test_tactic003.py" -v
    "$PY" -u "$HERE/tactic003.py" --root "$ROOT" --review "$REVIEW" --lab "$LAB" --gate "$GATE" --out "$RUN" --hours "$HOURS" --series "$SERIES" --qwen-model "$MODEL" --llama-server "$LLAMA"
) 2>&1 | tee "$LOG"
