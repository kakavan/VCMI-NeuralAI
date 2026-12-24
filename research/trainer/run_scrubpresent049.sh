#!/usr/bin/env bash
# Standalone launch, not a heredoc. Evidence collection runs on EXIT.
set -euo pipefail
exec </dev/null
ROOT="$HOME/Projects/VCMI-NeuralAI"
cd "$ROOT"
HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="/mnt/games/LinuxGames/vcmi/castle-native039/checkpoint049-r29.1/bin"
mkdir -p logs archives
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint049-r29.1-$STAMP.log"
OUT="$ROOT/archives/checkpoint049-r29.1-$STAMP.tar.gz"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    echo "===== COLLECT RESULTS ====="
    python3 "$HERE/pack_scrubpresent049.py" "$ROOT" "$LOG" "$OUT" --exit-code "$rc"
    local pack_rc=$?
    if [ "$pack_rc" -ne 0 ]; then
        echo "Evidence collector failed ($pack_rc); preserving launch log only."
        tar -czf "$OUT" -C "$ROOT" "logs/$(basename "$LOG")"
    fi
    if [ -f "$OUT" ] && gzip -t "$OUT"; then
        ls -lh "$OUT"
        sha256sum "$OUT"
        echo "SEND THIS FILE: $OUT"
    else
        echo "ERROR: archive not created; launch log: $LOG"
        exit 1
    fi
    echo "Research exit code: $rc"
    if [ "$pack_rc" -ne 0 ]; then exit 1; fi
    exit "$rc"
}
trap collect EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
set +e
(
    set -euo pipefail
    git -C "$HERE" rev-parse HEAD
    echo "===== TEST SCRUBPRESENT049 R29.1 ====="
    python3 -m py_compile "$HERE/scrubpresent049.py" "$HERE/preview049_patch.py" "$HERE/corpse049_patch.py" "$HERE/viewround049_patch.py" "$HERE/scrub049_patch.py" "$HERE/scrubpresent049_patch.py" "$HERE/pack_scrubpresent049.py"
    for test in checkpoint049 recorder049 client049 live049 preview049 corpse049 viewround049 scrub049 scrubpresent049 pack_preview049; do
        python3 "$HERE/test_$test.py" -v
    done
    echo "===== BUILD SCRUBPRESENT049 R29.1 ====="
    bash -n "$HERE/build_scrubpresent049.sh"
    if [ ! -e "$BIN" ]; then bash "$HERE/build_scrubpresent049.sh"; else
        (cd "$BIN" && sha256sum -c SHA256SUMS)
        strings "$BIN/vcmiclient" | grep -F "SCRUB049_READY"
        strings "$BIN/vcmiclient" | grep -F "SCRUB049_PRESENTED"
    fi
    echo "===== NATIVE INDEXED PREVIEW ====="
    python3 -u "$HERE/scrubpresent049.py" --root "$ROOT" --bin "$BIN" --archive "$ROOT/archives/castle-native039-20261223-162913-b2548f.tar.gz"
) 2>&1 | tee "$LOG"
RC=("${PIPESTATUS[@]}")
set -e
if [ "${RC[1]}" -ne 0 ]; then exit "${RC[1]}"; fi
exit "${RC[0]}"
