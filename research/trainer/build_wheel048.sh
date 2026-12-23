#!/usr/bin/env bash
# Build an opt-in replay client using the existing experimental Native039 cache.
# Restore original source and ordinary executable on exit. Never touch G001/G002.
set -euo pipefail
ROOT="$(cd "$1" && pwd)"
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="/mnt/games/LinuxGames/vcmi/castle-native039"
SRC="$BASE/src/client/CPlayerInterface.cpp"
DISPATCH="$BASE/src/client/gui/EventDispatcher.cpp"
BUILD="$BASE/build"
BIN="$BUILD/bin"
mountpoint -q /mnt/games
test -f "$SRC" && test ! -L "$SRC"
test -f "$DISPATCH" && test ! -L "$DISPATCH"
test -x "$BIN/vcmiclient" && test ! -L "$BIN/vcmiclient"
test -x "$BIN/vcmiserver"
test -f "$BIN/libvcmi.so" && test ! -L "$BIN/libvcmi.so"
test "$(git -C "$BASE/src" rev-parse HEAD)" = 5f7a0bcededbbf955621cc11ca6fbaba3aeb191c
exec 9>"$BASE/native.lock"
flock -n 9
if pgrep -x vcmiclient >/dev/null || pgrep -x vcmiserver >/dev/null || pgrep -x vcmiclient-trai >/dev/null; then
    echo "Close all VCMI sessions before the replay build."
    exit 1
fi
python3 -m py_compile "$HERE/rewind048_patch.py"
BACKUP="$(mktemp -d "$BASE/trainer048-wheel-backup-XXXXXXXX")"
cp -p "$SRC" "$BACKUP/CPlayerInterface.cpp"
cp -p "$DISPATCH" "$BACKUP/EventDispatcher.cpp"
cp -p --reflink=auto "$BIN/vcmiclient" "$BACKUP/vcmiclient"
cp -p --reflink=auto "$BIN/libvcmi.so" "$BACKUP/libvcmi.so"
cp -p --reflink=auto "$BIN/vcmiserver" "$BACKUP/vcmiserver"
python3 "$HERE/wheel048_patch.py" "$SRC" "$DISPATCH" "$BACKUP"
restore() {
    local rc=$?
    trap - EXIT
    cp -p "$BACKUP/CPlayerInterface.cpp" "$SRC"
    cp -p "$BACKUP/EventDispatcher.cpp" "$DISPATCH"
    cmp "$BACKUP/CPlayerInterface.cpp" "$SRC"
    cmp "$BACKUP/EventDispatcher.cpp" "$DISPATCH"
    # Restore the normal executable atomically, retaining the backup.
    cp -p --reflink=auto "$BACKUP/vcmiclient" "$BIN/.vcmiclient-restore-$$"
    mv -T "$BIN/.vcmiclient-restore-$$" "$BIN/vcmiclient"
    for file in libvcmi.so vcmiserver; do
        cp -p --reflink=auto "$BACKUP/$file" "$BIN/.$file-restore-$$"
        mv -T "$BIN/.$file-restore-$$" "$BIN/$file"
        cmp "$BACKUP/$file" "$BIN/$file"
    done
    cmp "$BACKUP/vcmiclient" "$BIN/vcmiclient"
    echo "TRAINER048_ORIGINAL_RESTORED $BACKUP"
    exit "$rc"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
cp "$BACKUP/patched.cpp" "$SRC"
cp "$BACKUP/dispatcher-patched.cpp" "$DISPATCH"
JOBS="$(nproc)"
if [ "$JOBS" -gt 20 ]; then JOBS=20; fi
export NINJA_STATUS='[%f/%t | %p | ETA %E] '
cmake --build "$BUILD" --target vcmiclient --parallel "$JOBS"
cp -p --reflink=auto "$BIN/vcmiclient" "$BIN/.vcmiclient-trainer048-wheel-$$"
mv -T "$BIN/.vcmiclient-trainer048-wheel-$$" "$BIN/vcmiclient-trainer048-wheel"
echo "TRAINER048_CLIENT_READY $BIN/vcmiclient-trainer048-wheel"
