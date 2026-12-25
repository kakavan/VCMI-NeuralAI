#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="/mnt/games/LinuxGames/vcmi/castle-native039"
SRC="$BASE/src"
BUILD="$BASE/build"
BIN="$BUILD/bin"
mountpoint -q /mnt/games
exec 9>"$BASE/native.lock"
flock -n 9
if pgrep -x vcmiclient >/dev/null || pgrep -x vcmiserver >/dev/null || pgrep -x vcmiclient-repl >/dev/null; then
    echo "Close all VCMI sessions first."
    exit 1
fi
test "$(git -C "$SRC" rev-parse HEAD)" = 5f7a0bcededbbf955621cc11ca6fbaba3aeb191c
python3 -m py_compile "$HERE/patch_dual042.py" "$HERE/dual042.py"
BACKUP="$(mktemp -d "$BASE/checkpoint-search-r1b-auto-r2-backup-XXXXXXXX")"
echo "DUAL042_BACKUP $BACKUP"
sources=(client/Client.cpp AI/MMAI/BAI/v15/castle_native039.h AI/MMAI/BAI/v15/BAI_v15.cpp server/battles/BattleProcessor.cpp)
test ! -e "$BASE/checkpoint-search-r1b-auto-r2"
sources+=(lib/battle/BattleInfo.cpp lib/battle/BattleInfo.h AI/MMAI/BAI/v15/state_v15.cpp AI/MMAI/BAI/v15/state_v15.h)
python3 "$HERE/recorder049.py" "$SRC" > "$BACKUP/recorder-files.txt"
mapfile -t recorders < "$BACKUP/recorder-files.txt"
for f in "${recorders[@]}"; do
    found=0
    for existing in "${sources[@]}"; do
        if [ "$existing" = "$f" ]; then found=1; break; fi
    done
    if [ "$found" = 0 ]; then sources+=("$f"); fi
done
outputs=(vcmiclient vcmiserver libvcmi.so)
for f in "${sources[@]}"; do
    test -f "$SRC/$f" && test ! -L "$SRC/$f"
    mkdir -p "$BACKUP/src/$(dirname "$f")"
    cp -p "$SRC/$f" "$BACKUP/src/$f"
done
for f in "${outputs[@]}"; do
    test -f "$BIN/$f" && test ! -L "$BIN/$f"
    mkdir -p "$BACKUP/bin/$(dirname "$f")"
    cp -p --reflink=auto "$BIN/$f" "$BACKUP/bin/$f"
done
python3 "$HERE/patch_dual042.py" "$SRC" "$BACKUP/patched"
python3 "$HERE/capture_search_patch.py" "$SRC" "$BACKUP/patched"
python3 "$HERE/suffix_r1b_patch.py" "$SRC" "$BACKUP/patched"
python3 "$HERE/graph_r1b_patch.py" "$SRC" "$BACKUP/patched"
python3 "$HERE/auto_r1b_r2_patch.py" "$SRC" "$BACKUP/patched"
python3 "$HERE/recorder049.py" "$SRC" --stage "$BACKUP/patched"
restore() {
    local rc=$?
    trap - EXIT
    for f in "${sources[@]}"; do cp -p "$BACKUP/src/$f" "$SRC/$f"; cmp "$BACKUP/src/$f" "$SRC/$f"; touch "$SRC/$f"; done
    for f in "${outputs[@]}"; do
        cp -p --reflink=auto "$BACKUP/bin/$f" "$BIN/$f.restore-$$"
        mv -T "$BIN/$f.restore-$$" "$BIN/$f"
        cmp "$BACKUP/bin/$f" "$BIN/$f"
    done
    echo "DUAL042_ORIGINAL_RESTORED $BACKUP"
    exit "$rc"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
for f in "${sources[@]}"; do cp "$BACKUP/patched/$f" "$SRC/$f"; done
# Source restoration previously preserved older mtimes, so Ninja reused R30.2
# object code against a facade without R30.2 symbols. Invalidate those objects
# through source timestamps, including the headers that alter dependent objects.
rebuild_sources=(client/CPlayerInterface.cpp client/GameEngine.cpp client/gui/EventDispatcher.cpp client/battle/BattleInterface.cpp client/battle/BattleStacksController.cpp client/battle/BattleStacksController.h lib/battle/BattleInfo.h clientsdl2/render/ScreenHandler.cpp)
for f in "${sources[@]}" "${rebuild_sources[@]}"; do
    test -f "$SRC/$f"
    test ! -L "$SRC/$f"
done
if grep -E 'VCMI_INTERACTIVE049_DIR|checkpoint049MMAIRoot|checkpoint049CaptureBonusLists|checkpoint049ApplyViewRound' "$SRC/client/CPlayerInterface.cpp"; then
    echo "ERROR: source itself still contains trainer hooks; refusing build."
    exit 1
fi
echo "CHECKPOINT_SEARCH_INVALIDATE_PREVIOUS_TRAINER_OBJECTS"
for f in "${rebuild_sources[@]}"; do
    touch "$SRC/$f"
    echo "CHECKPOINT_SEARCH_INVALIDATED $f"
done

JOBS="$(nproc)"
if [ "$JOBS" -gt 20 ]; then JOBS=20; fi
export NINJA_STATUS='[%f/%t | %p | ETA %E] '
# Force the exact object named by the two failed linker diagnostics to be
# rebuilt, rather than relying solely on source mtimes. Preserve the old object.
OBJ="client/CMakeFiles/vcmiclientcommon.dir/CPlayerInterface.cpp.o"
ninja -C "$BUILD" -t query "$OBJ" > "$BACKUP/client-object-query.txt"
if [ -e "$BUILD/$OBJ" ]; then
    test -f "$BUILD/$OBJ"
    test ! -L "$BUILD/$OBJ"
    mv -T "$BUILD/$OBJ" "$BACKUP/CPlayerInterface.cpp.o.previous"
fi
test ! -e "$BUILD/$OBJ"
echo "CHECKPOINT_SEARCH_REBUILD_CLIENT_OBJECT $OBJ"
ninja -C "$BUILD" -j "$JOBS" "$OBJ"
test -s "$BUILD/$OBJ"
nm -C -u "$BUILD/$OBJ" > "$BACKUP/client-object-undefined.txt"
if grep -E "checkpoint049CaptureBonusLists|checkpoint049ApplyViewRound|checkpoint049MMAIRoot" "$BACKUP/client-object-undefined.txt"; then
    echo "ERROR: recompiled client object still depends on trainer-only symbols"; exit 1
fi
echo "CHECKPOINT_SEARCH_CLIENT_OBJECT_CLEAN"
cmake --build "$BUILD" --target vcmiclient vcmiserver --parallel "$JOBS"
DEST="$BASE/checkpoint-search-r1b-auto-r2"
test ! -e "$DEST"
STAGE="$(mktemp -d "$BASE/checkpoint-search-r1b-auto-r2-stage-XXXXXXXX")"
mkdir -p "$STAGE/bin/AI"
for f in "$BIN"/*; do
    n="$(basename "$f")"
    case "$n" in AI|vcmiclient|vcmiserver|libvcmi.so) continue;; esac
    ln -s "$f" "$STAGE/bin/$n"
done
if [ -d "$BIN/AI" ]; then
    for f in "$BIN/AI"/*; do
        [ -e "$f" ] || continue
        n="$(basename "$f")"
        ln -s "$f" "$STAGE/bin/AI/$n"
    done
fi
for f in "${outputs[@]}"; do cp -p --reflink=auto "$BIN/$f" "$STAGE/bin/$f"; done
# Both executables must resolve the new private facade library.
for executable in vcmiclient vcmiserver; do
    LD_LIBRARY_PATH="$STAGE/bin" ldd "$STAGE/bin/$executable" > "$BACKUP/$executable.ldd"
    grep -F "libvcmi.so => $STAGE/bin/libvcmi.so " "$BACKUP/$executable.ldd"
done
nm -D --defined-only -C "$STAGE/bin/libvcmi.so" > "$BACKUP/symbols.txt"
grep -F 'checkpoint049VerifyShadow(' "$BACKUP/symbols.txt"
grep -F 'checkpointR1BLoad(' "$BACKUP/symbols.txt"
grep -F 'checkpointR1BPolicy(' "$BACKUP/symbols.txt"
strings "$STAGE/bin/vcmiclient" | grep -Fx VCMI_CHECKPOINT_SEARCH_DIR
strings "$STAGE/bin/vcmiserver" | grep -Fx VCMI_CHECKPOINT_SEARCH_DIR
strings "$STAGE/bin/vcmiserver" | grep -Fx VCMI_CHECKPOINT_R1B_ROOTS
# Guard against the precise stale R30.2 client seen in the failed link.
strings "$STAGE/bin/vcmiclient" > "$BACKUP/client.strings"
if grep -E 'R30.2 HUMAN CONTROL READY|VCMI_INTERACTIVE049_DIR' "$BACKUP/client.strings"; then
    echo "ERROR: stale interactive client in research binary"; exit 1
fi
(cd "$STAGE/bin" && sha256sum vcmiclient vcmiserver libvcmi.so > SHA256SUMS)
mv -T "$STAGE" "$DEST"
echo "DUAL042_ENGINE_READY $DEST/bin"
