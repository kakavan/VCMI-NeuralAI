#!/usr/bin/env bash
set -euo pipefail
exec </dev/null
ROOT="/mnt/pci1_hp/Projects/VCMI-NeuralAI"
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
OLD="$ROOT/programs/dual042-runtime"
NEW="$ROOT/programs/checkpoint-search-r1b-multi-systemort-bin"
mkdir -p logs archives castle-checkpoint-search-r1b-multi
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint-search-r1b-multi-$STAMP.log"
OUT="$ROOT/archives/checkpoint-search-r1b-multi-$STAMP.tar.gz"
RUN="$ROOT/castle-checkpoint-search-r1b-multi/$STAMP"
PACK="$(mktemp -d "$ROOT/castle-checkpoint-search-r1b-multi/.compact-XXXXXXXX")"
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
        for f in autonomous-result.json cold/cold-decisions.jsonl cold/receipt.json "capture/$name/graph-result.json" "capture/$name/receipt.json";do
            if [ -f "$lane/$f" ];then mkdir -p "$dst/$(dirname "$f")";cp "$lane/$f" "$dst/$f";fi
        done
        for p in cold/proof "capture/$name/proof" "plans/$name";do
            if [ -d "$lane/$p" ];then mkdir -p "$dst/$(dirname "$p")";cp -a "$lane/$p" "$dst/$p";fi
        done
    done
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
    "$PY" -m py_compile "$HERE/auto_r1b_multi.py"
    exec 9>"$ROOT/castle-dual042/campaign.lock";flock -n 9
    bash -n "$HERE/build_native039_server_multi.sh"
    bash "$HERE/build_native039_server_multi.sh"
    (cd "$NEW" && sha256sum -c SHA256SUMS)
    RT="$ROOT/programs/checkpoint-search-r1b-multi-systemort-runtime"
    # Private runtime overlay, original runtime read-only. Unique destination.
    if [ ! -d "$RT" ]; then
        TMP="$(mktemp -d "$ROOT/programs/.checkpoint-search-r1b-multi-systemort-runtime-XXXXXXXX")"
        mkdir -p "$TMP/bin" "$TMP/compat/onnxruntime"
        # Empty private compatibility directory: worker retains its existing path contract.
        # The server engine must resolve ONNX Runtime through the system loader.
        for f in "$OLD"/*; do
            case "$(basename "$f")" in bin|compat) continue;; esac
            ln -s "$f" "$TMP/$(basename "$f")"
        done
        for f in "$OLD/bin"/*; do
            n="$(basename "$f")"
            case "$n" in vcmiclient|vcmiserver|libvcmi.so|SHA256SUMS|libonnxruntime*) continue;; esac
            ln -s "$f" "$TMP/bin/$n"
        done
        cp --reflink=auto "$NEW/vcmiclient" "$NEW/vcmiserver" "$NEW/libvcmi.so" "$NEW/SHA256SUMS" "$TMP/bin/"
        mv -T --no-clobber "$TMP" "$RT"
        test ! -e "$TMP"
    fi
    cmp "$RT/bin/SHA256SUMS" "$NEW/SHA256SUMS"
    (cd "$RT/bin" && sha256sum -c SHA256SUMS)
    test ! -L "$RT/compat"
    test ! -L "$RT/compat/onnxruntime"
    test -d "$RT/compat/onnxruntime"
    test -z "$(find "$RT/compat/onnxruntime" -mindepth 1 -print -quit)"
    test -z "$(find "$RT/bin" -maxdepth 1 -name 'libonnxruntime*' -print -quit)"
    bash "$HERE/check_native039_systemort.sh" "$RT/bin" "$RT/bin:$RT/compat/onnxruntime" "$PACK"
    "$PY" -u "$HERE/auto_r1b_multi.py" --root "$ROOT" --runtime "$RT" --roots "$ROOT/castle-checkpoint-search-r1b/20261225-160931-231083" --run "$RUN"
) 2>&1 | tee "$LOG"
