#!/usr/bin/env bash
# Recover only the identifiable interrupted Trainer048 restore; never rebuild.
set -euo pipefail
BASE="/mnt/games/LinuxGames/vcmi/castle-native039"
BIN="$BASE/build/bin"
SRC="$BASE/src/client/CPlayerInterface.cpp"
mountpoint -q /mnt/games
exec 9>"$BASE/native.lock"
flock -n 9
if pgrep -x vcmiclient >/dev/null || pgrep -x vcmiserver >/dev/null || pgrep -x vcmiclient-trai >/dev/null; then
    echo "Close all VCMI sessions first."
    exit 1
fi
test -x "$BIN/vcmiclient-trainer048"
cmp "$BIN/vcmiclient" "$BIN/vcmiclient-trainer048"
shopt -s nullglob
matches=()
for backup in "$BASE"/trainer048-backup-*; do
    test -d "$backup" || continue
    for f in CPlayerInterface.cpp vcmiclient vcmiserver libvcmi.so patched.cpp; do
        if [ ! -f "$backup/$f" ] || [ -L "$backup/$f" ]; then continue 2; fi
    done
    cmp -s "$SRC" "$backup/CPlayerInterface.cpp" || continue
    for pending in "$BIN"/.vcmiclient-restore-[0-9]*; do
        if [ -f "$pending" ] && [ ! -L "$pending" ] && cmp -s "$pending" "$backup/vcmiclient"; then
            matches+=("$backup")
            break
        fi
    done
done
if [ "${#matches[@]}" -ne 1 ]; then
    printf 'TRAINER048_RECOVERY_AMBIGUOUS: %s matching backups\n' "${#matches[@]}"
    printf '%s\n' "${matches[@]}"
    exit 1
fi
BACKUP="${matches[0]}"
echo "TRAINER048_RECOVERY_BACKUP $BACKUP"
# Stage all originals before replacing anything. Keep every backup and temporary file.
for f in vcmiclient libvcmi.so vcmiserver; do
    tmp="$BIN/.$f-recovery-$$"
    test ! -e "$tmp"
    cp -p --reflink=auto "$BACKUP/$f" "$tmp"
    cmp "$BACKUP/$f" "$tmp"
done
for f in vcmiclient libvcmi.so vcmiserver; do
    mv -T "$BIN/.$f-recovery-$$" "$BIN/$f"
    cmp "$BACKUP/$f" "$BIN/$f"
done
cmp "$BACKUP/CPlayerInterface.cpp" "$SRC"
sha256sum "$BIN/vcmiclient" "$BIN/vcmiclient-trainer048" "$BIN/libvcmi.so" "$BIN/vcmiserver"
echo "TRAINER048_ORIGINAL_RESTORED $BACKUP"
