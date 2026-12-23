#!/usr/bin/env bash
# Build an opt-in replay client using the existing experimental Native039 cache.
# Restore original source and ordinary executable on exit. Never touch G001/G002.
set -euo pipefail
ROOT="$(cd "$1" && pwd)"
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="/mnt/games/LinuxGames/vcmi/castle-native039"
SRC="$BASE/src/client/CPlayerInterface.cpp"
BUILD="$BASE/build"
BIN="$BUILD/bin"
mountpoint -q /mnt/games
test -f "$SRC" && test ! -L "$SRC"
test -x "$BIN/vcmiclient" && test ! -L "$BIN/vcmiclient"
test -x "$BIN/vcmiserver"
test "$(git -C "$BASE/src" rev-parse HEAD)" = 5f7a0bcededbbf955621cc11ca6fbaba3aeb191c
exec 9>"$BASE/native.lock"
flock -n 9
if pgrep -x vcmiclient >/dev/null || pgrep -x vcmiserver >/dev/null; then
    echo "Close all VCMI sessions before the replay build."
    exit 1
fi
python3 -m py_compile "$HERE/native_replay042.py"
BACKUP="$(mktemp -d "$BASE/replay042-backup-XXXXXXXX")"
cp -p "$SRC" "$BACKUP/CPlayerInterface.cpp"
cp -p --reflink=auto "$BIN/vcmiclient" "$BACKUP/vcmiclient"
python3 "$HERE/native_replay042.py" patch "$SRC" "$BACKUP/patched.cpp"
restore() {
    local rc=$?
    trap - EXIT
    cp -p "$BACKUP/CPlayerInterface.cpp" "$SRC"
    # Restore the normal executable atomically, retaining the backup.
    cp -p --reflink=auto "$BACKUP/vcmiclient" "$BIN/.vcmiclient-restore-$$"
    mv -T "$BIN/.vcmiclient-restore-$$" "$BIN/vcmiclient"
    echo "REPLAY042_ORIGINAL_RESTORED $BACKUP"
    exit "$rc"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
cp "$BACKUP/patched.cpp" "$SRC"
JOBS="$(nproc)"
if [ "$JOBS" -gt 20 ]; then JOBS=20; fi
export NINJA_STATUS='[%f/%t | %p | ETA %E] '
cmake --build "$BUILD" --target vcmiclient --parallel "$JOBS"
cp -p --reflink=auto "$BIN/vcmiclient" "$BIN/.vcmiclient-replay042-$$"
mv -T "$BIN/.vcmiclient-replay042-$$" "$BIN/vcmiclient-replay042"
echo "REPLAY042_CLIENT_READY $BIN/vcmiclient-replay042"
