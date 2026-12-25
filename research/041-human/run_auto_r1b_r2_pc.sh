#!/usr/bin/env bash
set -euo pipefail
exec </dev/null
ROOT="$HOME/Projects/VCMI-NeuralAI"
HERE="$(cd "$(dirname "$0")" && pwd)"
REMOTE="$HOME/media_remote/mnt/pci1_hp/Projects/VCMI-NeuralAI"
BASE="/mnt/games/LinuxGames/vcmi/castle-native039"
BIN="$BASE/checkpoint-search-r1b-auto-r2/bin"
mkdir -p "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint-search-r1b-auto-r2-build-$STAMP.log"
OUT="$ROOT/archives/checkpoint-search-r1b-auto-r2-build-$STAMP.tar.gz"
collect() {
    local rc=$?
    trap - EXIT
    tar -czf "$OUT" -C "$ROOT" "logs/$(basename "$LOG")"
    ls -lh "$OUT"
    sha256sum "$OUT"
    echo "SEND THIS FILE: $OUT"
    echo "Research exit code: $rc"
    exit "$rc"
}
trap collect EXIT
(
    set -euo pipefail
    cd "$ROOT"
    python3 -m py_compile "$HERE/capture_search_patch.py" "$HERE/suffix_r1b_patch.py" "$HERE/graph_r1b_patch.py" "$HERE/graph_r1b.py" "$HERE/auto_r1b_r2_patch.py" "$HERE/auto_r1b.py"
    python3 "$HERE/test_capture_search_patch.py" -v
    if [ ! -d "$BIN" ]; then bash "$HERE/build_auto_r1b_r2.sh"; fi
    test -f "$BIN/SHA256SUMS"
    (cd "$BIN" && sha256sum -c SHA256SUMS)
    test -d "$REMOTE/programs/dual042-runtime/bin"
    DEST="$REMOTE/programs/checkpoint-search-r1b-auto-r2-bin"
    if [ -e "$DEST" ]; then
        cmp "$BIN/SHA256SUMS" "$DEST/SHA256SUMS"
        (cd "$DEST" && sha256sum -c SHA256SUMS)
    else
        STAGE="$(mktemp -d "$REMOTE/programs/.checkpoint-search-r1b-auto-r2-transfer-XXXXXXXX")"
        rsync -a --no-owner --no-group --info=progress2 "$BIN/vcmiclient" "$BIN/vcmiserver" "$BIN/libvcmi.so" "$BIN/SHA256SUMS" "$STAGE/"
        (cd "$STAGE" && sha256sum -c SHA256SUMS)
        mv -T --no-clobber "$STAGE" "$DEST"
        test ! -e "$STAGE"
    fi
    echo "CHECKPOINT_SEARCH_R1B_AUTO_R2_TRANSFER_READY $DEST"
) 2>&1 | tee "$LOG"
