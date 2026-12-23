#!/usr/bin/env bash
# Export the compiled pilot and its exact inputs over the existing mounted disk.
set -euo pipefail
ROOT="$(cd "$1" && pwd)"
REMOTE="$(cd "$2" && pwd)"
BIN="/mnt/games/LinuxGames/vcmi/castle-native039/dual042/bin"
PROFILE="/mnt/games/LinuxGames/vcmi/vcmi-015/profile"
NATIVE="$ROOT/programs/vcmi-native039-docs"
DEST="$REMOTE/programs/dual042-runtime"
command -v rsync >/dev/null
test -d "$REMOTE/data/factions/castle/human041"
test ! -e "$DEST"
test -f "$NATIVE/research/039-native/play_native039.py"
for f in vcmiclient vcmiserver libvcmi.so; do
    test -f "$BIN/$f" && test ! -L "$BIN/$f"
done
test -f "$PROFILE/config/vcmi/settings.json"
test -f "$PROFILE/config/vcmi/modSettings.json"
test -f "$ROOT/trainer021/trainer.py"
WEIGHT="$ROOT/models/CASTLE/G0031-B/weights.json"
printf '%s  %s\n' '0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd' "$WEIGHT" | sha256sum -c -
mkdir -p "$REMOTE/programs"
STAGE="$(mktemp -d "$REMOTE/programs/.dual042-transfer-XXXXXXXX")"
echo "DUAL042_TRANSFER_STAGE $STAGE"
mkdir -p "$STAGE/bin" "$STAGE/profile/config/vcmi" "$STAGE/profile/data/vcmi" "$STAGE/trainer021/cases/B13" "$STAGE/native-docs"
copy() { rsync -aL --no-owner --no-group --info=progress2 "$@"; }
copy --exclude='*.a' "$BIN/" "$STAGE/bin/"
copy "$PROFILE/config/vcmi/settings.json" "$PROFILE/config/vcmi/modSettings.json" "$STAGE/profile/config/vcmi/"
for n in Data Mods Mp3; do
    if [ -d "$PROFILE/data/vcmi/$n" ]; then
        copy "$PROFILE/data/vcmi/$n" "$STAGE/profile/data/vcmi/"
    fi
done
copy "$ROOT/trainer021/trainer.py" "$STAGE/trainer021/"
for f in start.args start.packet original.result game.vsgm1 hashes.json; do
    copy "$ROOT/trainer021/cases/B13/$f" "$STAGE/trainer021/cases/B13/"
done
copy --exclude='__pycache__' "$NATIVE/research/" "$STAGE/native-docs/research/"
copy "$WEIGHT" "$STAGE/weights.json"
git -C "$NATIVE" rev-parse HEAD > "$STAGE/native-docs-commit.txt"
git -C "$(dirname "$0")" rev-parse HEAD > "$STAGE/export-commit.txt"
(
    cd "$STAGE"
    test -z "$(find . -type l -print -quit)"
    find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 -r sha256sum > SHA256SUMS
)
mv -T --no-clobber "$STAGE" "$DEST"
test ! -e "$STAGE"
echo "DUAL042_TRANSFER_READY $DEST"
du -sh "$DEST"
