#!/usr/bin/env bash
# Recover only the staged R29.1 build from the reported invocation.
set -euo pipefail
shopt -s nullglob
BASE="/mnt/games/LinuxGames/vcmi/castle-native039"
BACKUP="$BASE/checkpoint049-r29.1-backup-lO0d5nmT"
DEST="$BASE/checkpoint049-r29.1"
ROOT="$HOME/Projects/VCMI-NeuralAI"
LOG="$ROOT/logs/checkpoint049-r29.1-20261224-213720-78301.log"
mountpoint -q /mnt/games
exec 9>"$BASE/native.lock"
flock -n 9
if pgrep -x vcmiclient >/dev/null || pgrep -x vcmiserver >/dev/null || pgrep -x vcmiclient-repl >/dev/null || pgrep -x vcmiclient-trai >/dev/null; then
    echo "Close all VCMI sessions first."
    exit 1
fi
test ! -e "$DEST"
test -d "$BACKUP"
test -f "$LOG"
grep -Fx "61cf86962de929d9da419c131b095844bdf71e55" "$LOG"
grep -Fx "CHECKPOINT049_BACKUP $BACKUP" "$LOG"
grep -F "Linking CXX executable bin/vcmiclient" "$LOG"
grep -Fx "CHECKPOINT049_ORIGINAL_RESTORED $BACKUP" "$LOG"
stages=("$BASE"/checkpoint049-r29.1-stage-*)
if (( "${#stages[@]}" != 1 )); then
    echo "RECOVERY049: expected exactly one staged R29.1 build, found ${#stages[@]}"
    printf '%s\n' "${stages[@]}"
    exit 1
fi
STAGE="${stages[0]}"
test -d "$STAGE/bin"
test "$STAGE" -nt "$BACKUP/patched/client/GameEngine.cpp"
echo "RECOVERY049_STAGE $STAGE"
# Verify original sources and binaries are still byte-identical to their backups.
while IFS= read -r -d '' p; do
    cmp "$p" "$BASE/src/${p#"$BACKUP/src/"}"
done < <(find "$BACKUP/src" -type f -print0)
for f in vcmiclient vcmiserver libvcmi.so; do
    cmp "$BACKUP/bin/$f" "$BASE/build/bin/$f"
    test -f "$STAGE/bin/$f" && test ! -L "$STAGE/bin/$f"
done
# Source-level proof and robust binary diagnostics. Do not waive the actual hook check.
grep -F 'SCRUB049_PRESENTED' "$BACKUP/patched/client/GameEngine.cpp"
grep -F 'screenHandlerInstance->screenShot();' "$BACKUP/patched/client/GameEngine.cpp"
grep -F 'milliseconds(1200)' "$BACKUP/patched/client/CPlayerInterface.cpp"
for f in vcmiclient vcmiserver; do
    strings "$STAGE/bin/$f" > "$BACKUP/$f.recovery.strings"
    grep -Fx 'VCMI_CHECKPOINT049_DIR' "$BACKUP/$f.recovery.strings"
done
S="$BACKUP/vcmiclient.recovery.strings"
echo "===== PRESENTATION HOOK DIAGNOSTICS ====="
grep -Ei 'scrub|frame-[^ ]|screenshot request|duplicate screenshot' "$S" | head -80 || true
# The info-level message is supplementary; the two distinct exception strings
# are tied to the new request and post-present validation branches.
for marker in VCMI_REPLAY042_HUMAN VCMI_CLIENT049_PROOF VCMI_LIVE049_DIR VCMI_PREVIEW049_DIR 'SCRUB049_READY' '049 scrub frame request boundary' '049 scrub present boundary' '049 screenshot request missing' '049 duplicate screenshot'; do
    if ! grep -F "$marker" "$S"; then
        echo "RECOVERY049_MISSING_MARKER $marker"
        exit 1
    fi
done
nm -D --defined-only -C "$STAGE/bin/libvcmi.so" > "$BACKUP/recovery.symbols"
for marker in 'checkpoint049SerializeBattle(' 'checkpoint049SerializeUnits(' 'checkpoint049VerifyShadow(' 'checkpoint049LoadLiveUnits(' 'checkpoint049TrainingLog()' 'checkpoint049SetTrainingLog(' 'checkpoint049DerivedProof' 'checkpoint049CaptureBonusLists(' 'checkpoint049ApplyViewRound('; do
    grep -F "$marker" "$BACKUP/recovery.symbols"
done
for executable in vcmiclient vcmiserver; do
    LD_LIBRARY_PATH="$STAGE/bin" ldd "$STAGE/bin/$executable" > "$BACKUP/$executable.recovery.ldd"
    grep -F "libvcmi.so => $STAGE/bin/libvcmi.so " "$BACKUP/$executable.recovery.ldd"
    if grep -F 'not found' "$BACKUP/$executable.recovery.ldd"; then exit 1; fi
done
(cd "$STAGE/bin" && sha256sum vcmiclient vcmiserver libvcmi.so > SHA256SUMS && sha256sum -c SHA256SUMS && cat SHA256SUMS)
mv -T "$STAGE" "$DEST"
echo "CHECKPOINT049_ENGINE_READY $DEST/bin"
