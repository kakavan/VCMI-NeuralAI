#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="/mnt/games/LinuxGames/vcmi/castle-native039"
SRC="$BASE/src"
BUILD="$BASE/build"
BIN="$BUILD/bin"
mountpoint -q /mnt/games
test ! -e "$BASE/checkpoint049-r26.1"
exec 9>"$BASE/native.lock"
flock -n 9
if pgrep -x vcmiclient >/dev/null || pgrep -x vcmiserver >/dev/null || pgrep -x vcmiclient-repl >/dev/null || pgrep -x vcmiclient-trai >/dev/null; then
    echo "Close all VCMI sessions first."
    exit 1
fi
test "$(git -C "$SRC" rev-parse HEAD)" = 5f7a0bcededbbf955621cc11ca6fbaba3aeb191c
python3 -m py_compile "$HERE/checkpoint049_patch.py"
BACKUP="$(mktemp -d "$BASE/checkpoint049-r26.1-backup-XXXXXXXX")"
echo "CHECKPOINT049_BACKUP $BACKUP"
sources=(AI/MMAI/BAI/v15/BAI_v15.cpp server/battles/BattleProcessor.cpp lib/battle/BattleInfo.cpp lib/battle/BattleInfo.h client/CPlayerInterface.cpp client/GameEngine.cpp client/battle/BattleStacksController.cpp client/battle/BattleStacksController.h)
# Inventory before modifying anything. Do not lose failures through process substitution.
python3 "$HERE/recorder049.py" "$SRC" > "$BACKUP/recorder-files.txt"
mapfile -t recorders < "$BACKUP/recorder-files.txt"
for f in "${recorders[@]}"; do
    found=0
    for existing in "${sources[@]}"; do
        if [ "$existing" = "$f" ]; then found=1; break; fi
    done
    if [ "$found" = 0 ]; then sources+=("$f"); fi
done
cat "$BACKUP/recorder-files.txt"
outputs=(vcmiclient vcmiserver libvcmi.so AI/libMMAI.so)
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
mkdir -p "$BACKUP/patched/server/battles" "$BACKUP/patched/lib/battle" "$BACKUP/patched/client"
python3 "$HERE/../041-human/native_replay042.py" patch "$SRC/client/CPlayerInterface.cpp" "$BACKUP/patched/client/CPlayerInterface.cpp"
python3 "$HERE/client049_patch.py" "$BACKUP/patched/client/CPlayerInterface.cpp" "$BACKUP/client-proof.cpp"
mv -T "$BACKUP/client-proof.cpp" "$BACKUP/patched/client/CPlayerInterface.cpp"
python3 "$HERE/checkpoint049_patch.py" "$SRC/server/battles/BattleProcessor.cpp" "$BACKUP/patched/server/battles/BattleProcessor.cpp"
python3 "$HERE/checkpoint049_patch.py" --library "$SRC/lib/battle/BattleInfo.cpp" "$BACKUP/patched/lib/battle/BattleInfo.cpp"
python3 "$HERE/live049_patch.py" "$BACKUP/patched"
python3 "$HERE/preview049_patch.py" "$SRC" "$BACKUP/patched"
python3 "$HERE/corpse049_patch.py" "$BACKUP/patched"
python3 "$HERE/viewround049_patch.py" "$SRC" "$BACKUP/patched"
python3 "$HERE/crosscommit049_patch.py" "$BACKUP/patched"
python3 "$HERE/mmahistory049_patch.py" "$SRC/AI/MMAI/BAI/v15/BAI_v15.cpp" "$BACKUP/patched/AI/MMAI/BAI/v15/BAI_v15.cpp"
python3 "$HERE/recorder049.py" "$SRC" --stage "$BACKUP/patched"
restore() {
    local rc=$?
    trap - EXIT
    for f in "${sources[@]}"; do cp -p "$BACKUP/src/$f" "$SRC/$f"; cmp "$BACKUP/src/$f" "$SRC/$f"; done
    for f in "${outputs[@]}"; do
        cp -p --reflink=auto "$BACKUP/bin/$f" "$BIN/$f.restore-$$"
        mv -T "$BIN/$f.restore-$$" "$BIN/$f"
        cmp "$BACKUP/bin/$f" "$BIN/$f"
    done
    echo "CHECKPOINT049_ORIGINAL_RESTORED $BACKUP"
    exit "$rc"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
for f in "${sources[@]}"; do cp "$BACKUP/patched/$f" "$SRC/$f"; done
JOBS="$(nproc)"
if [ "$JOBS" -gt 20 ]; then JOBS=20; fi
export NINJA_STATUS='[%f/%t | %p | ETA %E] '
cmake --build "$BUILD" --target vcmiserver vcmiclient MMAI --parallel "$JOBS"
nm -D --defined-only -C "$BIN/libvcmi.so" > "$BACKUP/libvcmi.symbols"
grep -F "checkpoint049SerializeBattle(BattleInfo const&)" "$BACKUP/libvcmi.symbols"
grep -F "checkpoint049SerializeUnits(" "$BACKUP/libvcmi.symbols"
grep -F "checkpoint049VerifyShadow(" "$BACKUP/libvcmi.symbols"
grep -F "checkpoint049LoadLiveUnits(" "$BACKUP/libvcmi.symbols"
grep -F "checkpoint049TrainingLog()" "$BACKUP/libvcmi.symbols"
grep -F "checkpoint049SetTrainingLog(char const*)" "$BACKUP/libvcmi.symbols"
# std::string return type may add GCC's [abi:cxx11] tag to the demangled name.
grep -E '^[[:xdigit:]]+[[:space:]]+T[[:space:]]+checkpoint049DerivedProof(\[abi:cxx11\])?\(BattleInfo const&\)$' "$BACKUP/libvcmi.symbols"
DEST="$BASE/checkpoint049-r26.1"
test ! -e "$DEST"
STAGE="$(mktemp -d "$BASE/checkpoint049-r26.1-stage-XXXXXXXX")"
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
        if [ "$n" = libMMAI.so ]; then continue; fi
        ln -s "$f" "$STAGE/bin/AI/$n"
    done
fi
for f in vcmiclient vcmiserver libvcmi.so AI/libMMAI.so; do cp -p --reflink=auto "$BIN/$f" "$STAGE/bin/$f"; done
strings "$STAGE/bin/AI/libMMAI.so" | grep -Fx "MMAI_HISTORY049_MATCH 5 16 round=1 actor=8"
(cd "$STAGE/bin" && sha256sum AI/libMMAI.so > MMAI.SHA256)
cat "$STAGE/bin/MMAI.SHA256"
# Do not use grep -q in a pipe with pipefail: consume the complete strings stream.
for executable in vcmiclient vcmiserver; do
    strings "$STAGE/bin/$executable" | grep -Fx "VCMI_CHECKPOINT049_DIR"
done
strings "$STAGE/bin/vcmiclient" | grep -Fx "VCMI_REPLAY042_HUMAN"
strings "$STAGE/bin/vcmiclient" | grep -Fx "VCMI_CLIENT049_PROOF"
strings "$STAGE/bin/vcmiclient" | grep -Fx "VCMI_LIVE049_DIR"
strings "$STAGE/bin/vcmiclient" | grep -Fx "VCMI_PREVIEW049_DIR"
strings "$STAGE/bin/vcmiclient" | grep -Fx "VCMI_CROSSCOMMIT049_DIR"
strings "$STAGE/bin/vcmiserver" | grep -Fx "VCMI_CROSSCOMMIT049_DIR"
grep -F "checkpoint049CaptureBonusLists(" "$BACKUP/libvcmi.symbols"
grep -F "checkpoint049ApplyViewRound(" "$BACKUP/libvcmi.symbols"
(cd "$STAGE/bin" && sha256sum vcmiclient vcmiserver libvcmi.so > SHA256SUMS)
cat "$STAGE/bin/SHA256SUMS"
# Both executables must resolve the new private facade library.
for executable in vcmiclient vcmiserver; do
    LD_LIBRARY_PATH="$STAGE/bin" ldd "$STAGE/bin/$executable" > "$BACKUP/$executable.ldd"
    grep -F "libvcmi.so => $STAGE/bin/libvcmi.so " "$BACKUP/$executable.ldd"
done
mv -T "$STAGE" "$DEST"
echo "CHECKPOINT049_ENGINE_READY $DEST/bin"
