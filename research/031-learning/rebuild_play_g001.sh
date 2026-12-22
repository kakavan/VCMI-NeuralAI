#!/usr/bin/env bash
# G001D.2: preserve the trainer021 source patches, rebuild on the primary PC.
set -euo pipefail

ROOT="$(cd "$1" && pwd)"
DOCS="$(cd "$(dirname "$0")/../.." && pwd)"
CASE=B9
if [ "$#" -ge 2 ]; then CASE="$2"; fi
PIN=5f7a0bcededbbf955621cc11ca6fbaba3aeb191c
REMOTE="$HOME/media_remote"
OLD="$REMOTE/mnt/pci1_hp/Projects/VCMI-NeuralAI/5f7a0bc/trainer021"
DEST=/mnt/games/LinuxGames/vcmi/g001-ort132
SRC="$DEST/src"
BUILD="$DEST/build"

for tool in git cmake ninja c++ tar python3 readelf ldd flock; do
    command -v "$tool" >/dev/null || { echo "Missing tool: $tool"; exit 2; }
done
mountpoint -q /mnt/games || { echo "Game disk /mnt/games is not mounted"; exit 2; }
test -f "$OLD/build/CMakeCache.txt"
test -f "$ROOT/trainer021/cases/$CASE/game.vsgm1"
printf '%s  %s\n' 0f9b9300dfd5fe07d121f45575c993a9d085f31997c38aebc13e560813254653 \
    "$ROOT/models/G001/G001-attacker.onnx" | sha256sum -c -

echo "===== SYSTEM / ONNX RUNTIME ====="
pacman -Q onnxruntime-cpu
test -e /usr/lib/libonnxruntime.so.1
readelf -W --version-info /usr/lib/libonnxruntime.so.1 | grep 'Name: VERS_' || true
df -h /mnt/games
free -h
mkdir -p "$DEST"
exec 9>"$DEST/build.lock"
flock -n 9 || { echo "Another G001 build is running"; exit 2; }

# Get the exact previously compiled trainer source, including replay/logging patches.
REMOTE_SRC="$(sed -n 's/^CMAKE_HOME_DIRECTORY:INTERNAL=//p' "$OLD/build/CMakeCache.txt")"
case "$REMOTE_SRC" in
    /mnt/pci1_hp/Projects/VCMI-NeuralAI/5f7a0bc/trainer021/*) ;;
    *) echo "Unexpected original source path: $REMOTE_SRC"; exit 2 ;;
esac
ORIG_SRC="$REMOTE$REMOTE_SRC"
test -f "$ORIG_SRC/CMakeLists.txt"
test -f "$ORIG_SRC/client/Client.cpp"
grep -q 'VCMI_TRAIN_ARMY' "$ORIG_SRC/client/Client.cpp"
grep -q 'VCMI_TRAIN_LOG' "$ORIG_SRC/server/battles/BattleActionProcessor.cpp"
grep -q 'VCMI_LAB019_REPLAY' "$ORIG_SRC/server/battles/BattleProcessor.cpp" ||
    grep -R -q 'VCMI_LAB019_REPLAY' "$ORIG_SRC/server" 
echo "EXACT_TRAINER_SOURCE $ORIG_SRC"

if [ ! -e "$SRC" ]; then
    STAGE="$(mktemp -d "$DEST/source-XXXXXXXX")"
    echo "===== COPY ORIGINAL PATCHED SOURCE ====="
    # Exclude server Git administration (may contain absolute worktree paths).
    # All source/submodule working files, including uncommitted trainer patches, are copied.
    tar -C "$ORIG_SRC" --exclude=.git --exclude=./build --exclude=./rel -cf - . |
        tar -C "$STAGE" -xf -
    git -C "$STAGE" init -q
    GOT=0
    for LOCAL in /mnt/games/LinuxGames/vcmi/neural-5f7a0bc /mnt/games/LinuxGames/vcmi; do
        if git -C "$LOCAL" cat-file -e "$PIN^{commit}" 2>/dev/null; then
            if git -C "$STAGE" fetch --no-tags --depth=1 "$LOCAL" "$PIN"; then
                GOT=1
                break
            fi
        fi
    done
    if [ "$GOT" = 0 ]; then
        git -C "$STAGE" fetch --no-tags --depth=1 https://github.com/vcmi/vcmi.git "$PIN"
    fi
    # Attach the original Git identity without checkout/reset --hard: keep the patched working tree.
    git -C "$STAGE" update-ref --no-deref HEAD "$PIN"
    git -C "$STAGE" reset --mixed -q "$PIN"
    test "$(git -C "$STAGE" rev-parse HEAD)" = "$PIN"
    for FILE in client/Client.cpp client/CPlayerInterface.cpp client/battle/BattleInterface.cpp \
        server/battles/BattleActionProcessor.cpp server/battles/BattleProcessor.cpp; do
        cmp "$ORIG_SRC/$FILE" "$STAGE/$FILE"
    done
    printf '%s\n' "$REMOTE_SRC" > "$STAGE/.g001-source-origin"
    mv -T "$STAGE" "$SRC"
fi

test "$(cat "$SRC/.g001-source-origin")" = "$REMOTE_SRC"
test "$(git -C "$SRC" rev-parse HEAD)" = "$PIN"
for FILE in client/Client.cpp client/CPlayerInterface.cpp client/battle/BattleInterface.cpp \
    server/battles/BattleActionProcessor.cpp server/battles/BattleProcessor.cpp; do
    cmp "$ORIG_SRC/$FILE" "$SRC/$FILE"
done
git -C "$SRC" diff --stat
echo "G001_TRAINER_SOURCE_PASS"

echo "===== CONFIGURE AGAINST LOCAL SYSTEM LIBRARIES ====="
cmake -S "$SRC" -B "$BUILD" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_BUILD_RPATH_USE_ORIGIN=ON \
    -DENABLE_MMAI=ON \
    -DENABLE_NULLKILLER2_AI=ON \
    -DENABLE_BATTLE_AI=ON \
    -DENABLE_STUPID_AI=ON \
    -DENABLE_SDL3=OFF \
    -DENABLE_LAUNCHER=OFF \
    -DENABLE_EDITOR=OFF \
    -DENABLE_TEMPLATE_EDITOR=OFF \
    -DENABLE_TEST=OFF \
    -DENABLE_DISCORD=OFF \
    -DENABLE_INNOEXTRACT=OFF \
    -DENABLE_GITVERSION=ON \
    -DONNXRUNTIME_ROOT=/usr

JOBS=20
if [ "$(nproc)" -lt "$JOBS" ]; then JOBS="$(nproc)"; fi
echo "===== BUILD, $JOBS parallel jobs ====="
export NINJA_STATUS='[%f/%t | %p | ETA %E] '
cmake --build "$BUILD" --parallel "$JOBS"

BIN="$BUILD/bin"
test -x "$BIN/vcmiclient"
test -x "$BIN/vcmiserver"
test -f "$BIN/libvcmi.so"
# At 5f7a0bc MMAI is an OBJECT library linked into libvcmi.so.
grep -Fx 'ENABLE_MMAI:BOOL=ON' "$BUILD/CMakeCache.txt"
ninja -C "$BUILD" -t query bin/libvcmi.so > "$DEST/libvcmi-link-inputs.txt"
grep -F 'AI/MMAI/CMakeFiles/MMAI.dir/BAI/v15/nn_model_v15.cpp.o' "$DEST/libvcmi-link-inputs.txt"
readelf -d "$BIN/libvcmi.so" > "$DEST/libvcmi-dynamic.txt"
grep -F 'libonnxruntime.so' "$DEST/libvcmi-dynamic.txt"

echo "===== CHECK FRESH BINARIES ====="
(
    cd "$BIN"
    export LD_LIBRARY_PATH="$BIN:$BIN/AI"
    for FILE in ./vcmiclient ./vcmiserver ./libvcmi.so; do
        echo "Dependencies: $FILE"
        ldd "$FILE" > "$DEST/$(basename "$FILE").ldd"
        cat "$DEST/$(basename "$FILE").ldd"
        if grep -F 'not found' "$DEST/$(basename "$FILE").ldd"; then exit 2; fi
    done
    ./vcmiclient --version
)
echo "G001_REBUILD_PREFLIGHT_PASS"

# Close the build lock only when the launched experimental battle has exited.
python3 -u "$DOCS/research/031-learning/play_g001.py" \
    --root "$ROOT" --case "$CASE" --bin-dir "$BIN"
