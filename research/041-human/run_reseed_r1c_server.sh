#!/usr/bin/env bash
set -euo pipefail
exec </dev/null
ROOT="/mnt/pci1_hp/Projects/VCMI-NeuralAI"
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
OLD="$ROOT/programs/dual042-runtime"
NEW="$ROOT/programs/checkpoint-search-r1c-systemort-bin"
mkdir -p logs archives castle-checkpoint-search-r1c
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint-search-r1c-$STAMP.log"
OUT="$ROOT/archives/checkpoint-search-r1c-$STAMP.tar.gz"
RUN="$ROOT/castle-checkpoint-search-r1c/$STAMP"
PACK="$(mktemp -d "$ROOT/castle-checkpoint-search-r1c/.compact-XXXXXXXX")"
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
        for f in result.json cold-decisions.jsonl root-request.json root-render.txt reseed.json root-roll.json reseed.request reseed.request.consumed worker.log bootstrap/actions.txt;do
            if [ -f "$lane/$f" ];then mkdir -p "$dst/$(dirname "$f")";cp "$lane/$f" "$dst/$f";fi
        done
        [ ! -d "$lane/proof" ] || cp -a "$lane/proof" "$dst/"
        [ ! -d "$lane/plans" ] || cp -a "$lane/plans" "$dst/"
    done
    [ ! -d "$RUN/plans" ] || cp -a "$RUN/plans" "$PACK/"
    [ ! -f "$NEW/SHA256SUMS" ] || cp "$NEW/SHA256SUMS" "$PACK/engine.sha256"
    # Keep symbol evidence even when a build publication gate fails.
    BASE="$ROOT/programs/castle-native039-server"
    if [ -f "$BASE/r1c-server-symbols.txt" ];then
        grep -E 'checkpoint049VerifyShadow|checkpointR1BLoad|checkpointR1BPolicy|reseedCombat053|CastleReseed053::' "$BASE/r1c-server-symbols.txt" > "$PACK/r1c-symbols.txt" || true
    fi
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
    "$PY" -m py_compile "$HERE/reseed_r1c.py" "$HERE/reseed_r1c_patch.py"
    "$PY" "$HERE/r1c_seed_receipt.py" -v
    exec 9>"$ROOT/castle-dual042/campaign.lock";flock -n 9
    bash -n "$HERE/build_native039_server_r1c.sh"
    bash "$HERE/build_native039_server_r1c.sh"
    (cd "$NEW" && sha256sum -c SHA256SUMS)
    RT="$ROOT/programs/checkpoint-search-r1c-systemort-runtime"
    # Private runtime overlay, original runtime read-only. Unique destination.
    if [ ! -d "$RT" ]; then
        TMP="$(mktemp -d "$ROOT/programs/.checkpoint-search-r1c-systemort-runtime-XXXXXXXX")"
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
    "$PY" -u "$HERE/reseed_r1c.py" --root "$ROOT" --runtime "$RT" --roots "$ROOT/castle-checkpoint-search-r1b/20261225-160931-231083" --run "$RUN" --workers 4
) 2>&1 | tee "$LOG"
