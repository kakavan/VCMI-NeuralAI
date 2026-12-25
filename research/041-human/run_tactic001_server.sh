#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
BASE="$ROOT/castle-tactic001"
mkdir -p "$BASE" "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$BASE/$STAMP"
LOG="$ROOT/logs/tactic001-$STAMP.log"
OUT="$ROOT/archives/tactic001-$STAMP.tar.gz"
PACK="$(mktemp -d "$BASE/.compact-XXXXXXXX")"
collect() {
    rc=$?
    trap - EXIT
    set +e
    cp "$LOG" "$PACK/launch.log"
    for f in report.json candidate-model.json selection.json development-samples.json root-features.json;do
        [ ! -f "$RUN/$f" ] || cp "$RUN/$f" "$PACK/"
    done
    for lane in "$RUN"/development-* "$RUN"/exam-*;do
        [ -d "$lane" ] || continue
        dst="$PACK/$(basename "$lane")";mkdir -p "$dst"
        for f in result.json cold-decisions.jsonl root-request.json reseed.json root-roll.json worker.log;do
            [ ! -f "$lane/$f" ] || cp "$lane/$f" "$dst/"
        done
        for f in "$lane"/proof/root-*/suffix-actions.txt "$lane"/proof/root-*/suffix-terminal.txt "$lane"/proof/root-*/isolation.txt;do
            [ ! -f "$f" ] || cp "$f" "$dst/"
        done
        if [ ! -f "$lane/result.json" ];then
            [ ! -d "$lane/proof" ] || cp -a "$lane/proof" "$dst/"
            find "$lane" -name console.log -type f -exec tail -100 {} \; > "$dst/engine-tail.log"
        fi
    done
    if tar -czf "$OUT" -C "$PACK" . && gzip -t "$OUT";then
        sha256sum "$OUT";ls -lh "$OUT";echo "SEND THIS FILE: $OUT"
    else
        echo "Archive failed; preserved $PACK";exit 1
    fi
    exit "$rc"
}
trap collect EXIT
(
    set -Eeuo pipefail
    free -h;df -h "$ROOT"
    exec 9>"$ROOT/castle-dual042/campaign.lock";flock -n 9
    test -d "$RT/bin"
    (cd "$RT/bin" && sha256sum -c SHA256SUMS)
    "$PY" -m py_compile "$HERE/tactic001.py"
    "$PY" -u "$HERE/tactic001.py" --root "$ROOT" --runtime "$RT" --roots "$ROOT/castle-checkpoint-search-r1b/20261225-160931-231083" --run "$RUN" --workers "${1:-12}"
) 2>&1 | tee "$LOG"
