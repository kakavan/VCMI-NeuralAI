#!/usr/bin/env bash
# Standalone launch, not a heredoc. Evidence collection runs on EXIT.
set -euo pipefail
exec </dev/null
ROOT="$HOME/Projects/VCMI-NeuralAI"
cd "$ROOT"
HERE="$(cd "$(dirname "$0")" && pwd)"
BIN="/mnt/games/LinuxGames/vcmi/castle-native039/checkpoint049-r26.3/bin"
mkdir -p logs archives
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint049-r28-$STAMP.log"
OUT="$ROOT/archives/checkpoint049-r28-$STAMP.tar.gz"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    echo "===== COLLECT RESULTS ====="
    python3 "$HERE/pack_terminalrewind049.py" "$ROOT" "$LOG" "$OUT" --exit-code "$rc"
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
    echo "===== TEST TERMINALREWIND049 R28 ====="
    python3 -m py_compile "$HERE/crosscommit049_r1.py" "$HERE/preview049_patch.py" "$HERE/corpse049_patch.py" "$HERE/viewround049_patch.py" "$HERE/crosscommit049_patch.py" "$HERE/mmahistory049_patch.py" "$HERE/pack_terminalrewind049.py"
    for test in checkpoint049 recorder049 client049 live049 preview049 corpse049 viewround049 crosscommit049 mmahistory049 pack_preview049; do
        python3 "$HERE/test_$test.py" -v
    done
    echo "===== REUSE VERIFIED R26.3 ENGINE ====="
    python3 -m py_compile "$HERE/terminalrewind049.py"
    python3 "$HERE/test_terminalrewind049.py" -v
    python3 -u "$HERE/terminalrewind049.py" --root "$ROOT" --bin "$BIN" --archive "$ROOT/archives/castle-native039-20261223-162913-b2548f.tar.gz"
) 2>&1 | tee "$LOG"
RC=("${PIPESTATUS[@]}")
set -e
if [ "${RC[1]}" -ne 0 ]; then exit "${RC[1]}"; fi
exit "${RC[0]}"
