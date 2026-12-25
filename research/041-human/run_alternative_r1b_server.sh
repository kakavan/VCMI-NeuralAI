#!/usr/bin/env bash
set -euo pipefail
exec </dev/null
ROOT="/mnt/pci1_hp/Projects/VCMI-NeuralAI"
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
OLD="$ROOT/programs/dual042-runtime"
NEW="$ROOT/programs/checkpoint-search-r1b-reuse-systemort-bin"
mkdir -p logs archives castle-checkpoint-search-r1b-alternative
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint-search-r1b-alternative-$STAMP.log"
OUT="$ROOT/archives/checkpoint-search-r1b-alternative-$STAMP.tar.gz"
RUN="$ROOT/castle-checkpoint-search-r1b-alternative/$STAMP"
PACK="$(mktemp -d "$ROOT/castle-checkpoint-search-r1b-alternative/.compact-XXXXXXXX")"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    cp "$LOG" "$PACK/launch.log"
    if [ -f "$RUN/report.json" ]; then cp "$RUN/report.json" "$PACK/report.json"; fi
    for lane in "$RUN"/root-*;do
        [ -d "$lane" ] || continue
        name="$(basename "$lane")"
        dst="$PACK/$name";mkdir -p "$dst"
        for f in result.json cold-decisions.jsonl bootstrap/actions.txt worker.log;do
            if [ -f "$lane/$f" ];then mkdir -p "$dst/$(dirname "$f")";cp "$lane/$f" "$dst/$f";fi
        done
        [ ! -d "$lane/proof" ] || cp -a "$lane/proof" "$dst/"
        [ ! -d "$lane/plans" ] || cp -a "$lane/plans" "$dst/"
    done
    [ ! -d "$RUN/plans" ] || cp -a "$RUN/plans" "$PACK/"
    [ ! -f "$NEW/SHA256SUMS" ] || cp "$NEW/SHA256SUMS" "$PACK/engine.sha256"
    if [ "$rc" -ne 0 ] && [ -d "$RUN" ];then
        find "$RUN" -name console.log -type f -exec tail -100 {} \; > "$PACK/engine-tail.log"
    fi
    tar -czf "$OUT" -C "$PACK" .
    if [ -f "$OUT" ] && gzip -t "$OUT"; then
        ls -lh "$OUT";sha256sum "$OUT";echo "SEND THIS FILE: $OUT"
    else
        echo "Archive failed; preserved $PACK"; exit 1
    fi
    echo "Research exit code: $rc"
    exit "$rc"
}
trap collect EXIT
(
    set -euo pipefail
    echo "===== SERVER MEMORY AND STORAGE ====="
    free -h
    df -h "$ROOT"
    df -i "$ROOT"
    ps -eo pid,comm,rss,%mem,%cpu --sort=-rss | head -n 16 || true
    available_kib=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
    test "$available_kib" -ge $((16*1024*1024)) || { echo "Insufficient available RAM for four workers (16 GiB conservative minimum)"; exit 1; }
    test "$(df -Pk "$ROOT" | awk 'END{print $4}')" -ge $((100*1024*1024))
    "$PY" -m py_compile "$HERE/alternative_r1b.py"
    exec 9>"$ROOT/castle-dual042/campaign.lock";flock -n 9
    RT="$ROOT/programs/checkpoint-search-r1b-reuse-systemort-runtime"
    test -d "$RT"
    cmp "$RT/bin/SHA256SUMS" "$NEW/SHA256SUMS"
    (cd "$RT/bin" && sha256sum -c SHA256SUMS)
    test ! -L "$RT/compat"
    test ! -L "$RT/compat/onnxruntime"
    test -d "$RT/compat/onnxruntime"
    test -z "$(find "$RT/compat/onnxruntime" -mindepth 1 -print -quit)"
    test -z "$(find "$RT/bin" -maxdepth 1 -name 'libonnxruntime*' -print -quit)"
    bash "$HERE/check_native039_systemort.sh" "$RT/bin" "$RT/bin:$RT/compat/onnxruntime" "$PACK"
    "$PY" -u "$HERE/alternative_r1b.py" --root "$ROOT" --runtime "$RT" --roots "$ROOT/castle-checkpoint-search-r1b/20261225-160931-231083" --run "$RUN" --workers 4
) 2>&1 | tee "$LOG"
