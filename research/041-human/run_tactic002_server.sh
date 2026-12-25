#!/usr/bin/env bash
set -Eeuo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
REVIEW="$ROOT/programs/qwen050-gate-00660ae-docs"
LAB="$ROOT/programs/vcmi-gym053-20261225-153210-219748"
GATE="$ROOT/data/factions/castle/qwen050/gym053-r2-20261225-155940-227700/reseed-check.json"
BASE="$ROOT/data/factions/castle/tactic002"
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$BASE/$STAMP"
LOG="$ROOT/logs/tactic002-$STAMP.log"
OUT="$ROOT/archives/tactic002-$STAMP.tar.gz"
PACK="$(mktemp -d "$ROOT/archives/.tactic002-XXXXXXXX")"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    cp "$LOG" "$PACK/launch.log"
    printf '%s\n' "$RUN" > "$PACK/run.txt"
    printf '%s\n' "$rc" > "$PACK/exit-code.txt"
    for f in report.json inputs.json source-plan.json source-summary.json positions.json branch-plan.json outcomes.json new-samples.json holdout-tactic002/report.json holdout-tactic002/manifest.json reference/A/weights.json reference/B/weights.json candidate/A/weights.json candidate/B/weights.json candidate/A/new-experience.npz candidate/B/new-experience.npz;do
        if [ -f "$RUN/$f" ];then mkdir -p "$PACK/$(dirname "$f")";cp "$RUN/$f" "$PACK/$f";fi
    done
    # Raw trajectories stay on the server. Compact per-battle receipts and
    # failed worker tails retained even if the campaign stops mid-block.
    for lane in "$RUN"/battles/* "$RUN"/holdout-tactic002/battles/*;do
        [ -d "$lane" ] || continue
        rel="$(realpath --relative-to="$RUN" "$lane")"
        dst="$PACK/$rel";mkdir -p "$dst"
        for f in lifecycle.json battle/result.json battle/reseed.json battle/root-roll.json battle/round-limit.json;do
            if [ -f "$lane/$f" ];then mkdir -p "$dst/$(dirname "$f")";cp "$lane/$f" "$dst/$f";fi
        done
        if [ ! -f "$lane/lifecycle.json" ] && [ -f "$lane/process.log" ];then tail -100 "$lane/process.log" > "$dst/process-tail.log";fi
    done
    if tar -czf "$OUT" -C "$PACK" . && gzip -t "$OUT";then
        ls -lh "$OUT";sha256sum "$OUT";echo "SEND THIS FILE: $OUT"
    else
        echo "Archive failed; preserved $PACK";exit 1
    fi
    echo "Research exit code: $rc";exit "$rc"
}
trap collect EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(
    set -Eeuo pipefail
    cd "$ROOT"
    free -h;df -h "$ROOT"
    exec 9>"$BASE/campaign.lock";flock -n 9
    test -d "$REVIEW"
    test -d "$LAB"
    test -f "$GATE"
    export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
    unset CASTLE_RESEED CASTLE_RESEED_TURN CASTLE_RESEED_REQUEST PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
    "$PY" -m py_compile "$HERE/tactic002.py" "$HERE/tactic002_worker.py"
    "$PY" -u "$HERE/tactic002.py" --root "$ROOT" --review "$REVIEW" --lab "$LAB" --gate "$GATE" --out "$RUN" --workers "${1:-8}"
) 2>&1 | tee "$LOG"
