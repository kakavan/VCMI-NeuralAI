#!/usr/bin/env bash
set -euo pipefail
exec </dev/null
ROOT="/mnt/pci1_hp/Projects/VCMI-NeuralAI"
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
OLD="$ROOT/programs/dual042-runtime"
NEW="$ROOT/programs/checkpoint-search-r1a-bin"
mkdir -p logs archives castle-checkpoint-search-r1a
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint-search-r1a-$STAMP.log"
OUT="$ROOT/archives/checkpoint-search-r1a-$STAMP.tar.gz"
RUN="$ROOT/castle-checkpoint-search-r1a/$STAMP"
PACK="$(mktemp -d "$ROOT/castle-checkpoint-search-r1a/.compact-XXXXXXXX")"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    cp "$LOG" "$PACK/launch.log"
    if [ -f "$RUN/report.json" ]; then cp "$RUN/report.json" "$PACK/report.json"; fi
    for slot in "$RUN"/r*-a*-rep*; do
        [ -d "$slot" ] || continue
        d="$PACK/$(basename "$slot")"; mkdir -p "$d"
        for f in evidence.json job.json; do
            [ ! -f "$slot/$f" ] || cp "$slot/$f" "$d/"
        done
        if [ ! -f "$slot/evidence.json" ]; then
            [ ! -f "$slot/worker.log" ] || tail -100 "$slot/worker.log" > "$d/worker-tail.log"
            find "$slot" -name console.log -type f -exec tail -80 {} \; > "$d/engine-tail.log"
            find "$slot/snapshots" -name '*stages.txt' -type f -exec cat {} \; > "$d/stages.log" 2>/dev/null
        fi
    done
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
    "$PY" -m py_compile "$HERE/capture_search.py"
    "$PY" "$HERE/test_capture_search_patch.py" -v
    (cd "$NEW" && sha256sum -c SHA256SUMS)
    RT="$ROOT/programs/checkpoint-search-r1a-runtime"
    # Private runtime overlay, original runtime read-only. Unique destination.
    if [ ! -d "$RT" ]; then
        TMP="$(mktemp -d "$ROOT/programs/.checkpoint-search-r1a-runtime-XXXXXXXX")"
        mkdir "$TMP/bin"
        for f in "$OLD"/*; do
            [ "$(basename "$f")" = bin ] || ln -s "$f" "$TMP/$(basename "$f")"
        done
        for f in "$OLD/bin"/*; do
            n="$(basename "$f")"
            case "$n" in vcmiclient|vcmiserver|libvcmi.so|SHA256SUMS) continue;; esac
            ln -s "$f" "$TMP/bin/$n"
        done
        cp --reflink=auto "$NEW/vcmiclient" "$NEW/vcmiserver" "$NEW/libvcmi.so" "$NEW/SHA256SUMS" "$TMP/bin/"
        mv -T --no-clobber "$TMP" "$RT"
        test ! -e "$TMP"
    fi
    cmp "$RT/bin/SHA256SUMS" "$NEW/SHA256SUMS"
    (cd "$RT/bin" && sha256sum -c SHA256SUMS)
    for f in vcmiclient vcmiserver; do
        LD_LIBRARY_PATH="$RT/bin:$RT/compat/onnxruntime" ldd "$RT/bin/$f" > "$PACK/$f.ldd"
        ! grep -F 'not found' "$PACK/$f.ldd"
        grep -F "libvcmi.so => $RT/bin/libvcmi.so " "$PACK/$f.ldd"
    done
    "$PY" -u "$HERE/capture_search.py" --root "$ROOT" --runtime "$RT" --run "$RUN" --workers 4
) 2>&1 | tee "$LOG"
