#!/usr/bin/env bash
set -Eeuo pipefail
trap 'rc=$?; printf "FAILED rc=%s file=%s line=%s command=%s\n" "$rc" "$0" "$LINENO" "$BASH_COMMAND" >&2; exit "$rc"' ERR
BASE="/mnt/games/LinuxGames/vcmi/castle-native039"
SRC="$BASE/src"
REMOTE="$HOME/media_remote/mnt/pci1_hp/Projects/VCMI-NeuralAI"
DEST="$REMOTE/programs/castle-native039-server"
PIN=5f7a0bcededbbf955621cc11ca6fbaba3aeb191c
echo "===== PC SOURCE TRANSFER PREFLIGHT ====="
printf 'Source: %s\nDestination: %s\n' "$SRC" "$DEST"
mountpoint -q /mnt/games
test -d "$REMOTE/programs/dual042-runtime/bin"
test "$(git -C "$SRC" rev-parse HEAD)" = "$PIN"
test -d "$SRC/.git"
exec 9>"$BASE/native.lock";flock -n 9
if [ -e "$DEST" ];then
    test -f "$DEST/source.sha256"
    (cd "$DEST/source" && sha256sum -c --quiet ../source.sha256)
    echo "NATIVE039_SOURCE_ALREADY_TRANSFERRED $DEST"
    exit 0
fi
du -sh "$SRC";df -h "$REMOTE"
test "$(df -Pk "$REMOTE" | awk 'END{print $4}')" -ge $((160*1024*1024))
STAGE="$(mktemp -d "$REMOTE/programs/.native039-source-XXXXXXXX")"
mkdir "$STAGE/source"
echo "===== COPY SOURCE ONLY ====="
rsync -a --no-owner --no-group --info=progress2 "$SRC/" "$STAGE/source/"
echo "===== VERIFY SOURCE BYTES ====="
(cd "$SRC" && find . -type f -print0 | sort -z | xargs -0 -r sha256sum) > "$STAGE/source.sha256"
(cd "$STAGE/source" && sha256sum -c --quiet ../source.sha256)
test "$(git -C "$STAGE/source" rev-parse HEAD)" = "$PIN"
test "$(git -C "$STAGE/source" rev-parse --absolute-git-dir)" = "$STAGE/source/.git"
grep -E '^(ENABLE_[A-Za-z0-9_]+|ONNXRUNTIME_ROOT|CMAKE_BUILD_TYPE|CMAKE_GENERATOR):' "$BASE/build/CMakeCache.txt" > "$STAGE/pc-build-options.txt"
mv -T --no-clobber "$STAGE" "$DEST"
test ! -e "$STAGE"
echo "NATIVE039_SOURCE_TRANSFER_READY $DEST"
