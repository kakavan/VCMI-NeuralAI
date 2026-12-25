#!/usr/bin/env bash
set -euo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
cd "$ROOT"
mkdir -p logs archives castle-checkpoint-search-r1b
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$ROOT/castle-checkpoint-search-r1b/$STAMP"
LOG="$ROOT/logs/checkpoint-search-r1b-$STAMP.log"
OUT="$ROOT/archives/checkpoint-search-r1b-$STAMP.tar.gz"
PACK="$(mktemp -d "$ROOT/archives/.checkpoint-r1b-XXXXXXXX")"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    cp "$LOG" "$PACK/console.log"
    if [ -f "$RUN/report.json" ];then cp "$RUN/report.json" "$PACK/";fi
    printf '%s\n' "$RUN" > "$PACK/run.txt"
    printf '%s\n' "$rc" > "$PACK/exit-code.txt"
    tar -czf "$OUT" -C "$PACK" . && gzip -t "$OUT" || { echo "Archive failed; preserved $PACK";exit 1; }
    ls -lh "$OUT";sha256sum "$OUT";echo "SEND THIS FILE: $OUT"
    echo "Research exit code: $rc";exit "$rc"
}
trap collect EXIT
(
    set -euo pipefail
    free -h;df -h "$ROOT"
    test "$(df -Pk "$ROOT" | awk 'END{print $4}')" -ge $((100*1024*1024))
    exec 9>"$ROOT/castle-dual042/campaign.lock";flock -n 9
    "$PY" -m py_compile "$HERE/prepare_roots_r1b.py"
    "$PY" -u "$HERE/prepare_roots_r1b.py" --root "$ROOT" --out "$RUN"
) 2>&1 | tee "$LOG"
