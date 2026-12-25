#!/usr/bin/env bash
set -Eeuo pipefail
trap 'rc=$?; printf "FAILED rc=%s file=%s line=%s command=%s\n" "$rc" "$0" "$LINENO" "$BASH_COMMAND" >&2; exit "$rc"' ERR
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
BASE="$ROOT/programs/castle-native039-server"
SRC="$BASE/source"
WORK="$BASE/work-r1c/src"
BUILD="$BASE/work-r1c/build"
BIN="$BUILD/bin"
DEST="$ROOT/programs/checkpoint-search-r1c-systemort-bin"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
PIN=5f7a0bcededbbf955621cc11ca6fbaba3aeb191c
command -v cmake;command -v ninja;command -v c++
echo "===== SERVER SOURCE PREFLIGHT ====="
printf 'Source: %s\nManifest: %s\n' "$SRC" "$BASE/source.sha256"
if [ ! -d "$SRC" ] || [ ! -f "$BASE/source.sha256" ]; then
    echo "SOURCE_TRANSFER_REQUIRED: run transfer_native039_source.sh once on the PC; source directory or manifest absent" >&2
    exit 1
fi
exec 8>"$BASE/native-build.lock";flock -n 8
test "$(git -C "$SRC" rev-parse HEAD)" = "$PIN"
test "$(git -C "$SRC" rev-parse --absolute-git-dir)" = "$SRC/.git"
test "$(df -Pk "$ROOT" | awk 'END{print $4}')" -ge $((160*1024*1024))
test "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" -ge $((40*1024*1024))
echo "===== VERIFY TRANSFERRED SOURCE ====="
(cd "$SRC" && sha256sum -c --quiet ../source.sha256)
"$PY" - "$SRC" <<'PYCODE'
import sys
from pathlib import Path
src=Path(sys.argv[1]).resolve()
for p in src.rglob('*'):
    if p.is_symlink() and (not p.resolve().is_relative_to(src) or not p.exists()):
        raise SystemExit('External or broken source symlink: '+str(p))
print('SOURCE_LINKS_OK')
PYCODE
DOC_COMMIT="$(git -C "$HERE" rev-parse HEAD)"
if [ -e "$DEST" ];then
    test "$(cat "$DEST/task-commit.txt")" = "$DOC_COMMIT"
    (cd "$DEST" && sha256sum -c SHA256SUMS)
    echo "REUSE_SERVER_BUILD $DEST"
    exit 0
fi
mkdir -p "$BASE/work-r1c"
if [ ! -e "$WORK" ];then
    STAGE="$(mktemp -d "$BASE/work-r1c/.source-XXXXXXXX")"
    cp -a --reflink=auto "$SRC/." "$STAGE/"
    mv -T --no-clobber "$STAGE" "$WORK"
    test ! -e "$STAGE"
fi
test "$(git -C "$WORK" rev-parse HEAD)" = "$PIN"
test "$(git -C "$WORK" rev-parse --absolute-git-dir)" = "$WORK/.git"
PATCHED="$(mktemp -d "$BASE/.r1c-patch-XXXXXXXX")"
echo "===== PREPARE PATCHES FROM IMMUTABLE SOURCE ====="
"$PY" -m py_compile "$HERE/patch_dual042.py" "$HERE/capture_search_patch.py" "$HERE/suffix_r1b_patch.py" "$HERE/graph_r1b_patch.py" "$HERE/auto_r1b_r2_patch.py"
"$PY" "$HERE/test_capture_search_patch.py" -v
"$PY" "$HERE/patch_dual042.py" "$SRC" "$PATCHED"
"$PY" "$HERE/capture_search_patch.py" "$SRC" "$PATCHED"
"$PY" "$HERE/suffix_r1b_patch.py" "$SRC" "$PATCHED"
"$PY" "$HERE/graph_r1b_patch.py" "$SRC" "$PATCHED"
"$PY" -m py_compile "$HERE/auto_r1b_multi_patch.py" "$HERE/auto_r1b_multi.py"
"$PY" -m py_compile "$HERE/reuse_r1b_patch.py" "$HERE/reuse_r1b.py"
"$PY" "$HERE/reuse_r1b_patch.py" "$SRC" "$PATCHED"
"$PY" "$HERE/recorder049.py" "$SRC" --stage "$PATCHED"
"$PY" -m py_compile "$HERE/reseed_r1c_patch.py"
"$PY" "$HERE/reseed_r1c_patch.py" "$SRC" "$PATCHED"
while IFS= read -r -d '' f;do
    rel="$(realpath --relative-to="$PATCHED" "$f")"
    test -f "$WORK/$rel";test ! -L "$WORK/$rel"
    if ! cmp -s "$f" "$WORK/$rel";then cp "$f" "$WORK/$rel";fi
done < <(find "$PATCHED" -type f -print0)
if grep -E 'VCMI_INTERACTIVE049_DIR|checkpoint049MMAIRoot|checkpoint049CaptureBonusLists|checkpoint049ApplyViewRound' "$WORK/client/CPlayerInterface.cpp";then
    echo "Unexpected trainer-only source";exit 1
fi
echo "===== CONFIGURE SERVER NATIVE BUILD ====="
cmake -S "$WORK" -B "$BUILD" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_BUILD_RPATH_USE_ORIGIN=ON \
    -DENABLE_MMAI=ON -DENABLE_BATTLE_AI=ON -DENABLE_STUPID_AI=ON \
    -DENABLE_NULLKILLER2_AI=ON -DENABLE_SDL3=OFF -DENABLE_LAUNCHER=OFF \
    -DENABLE_EDITOR=OFF -DENABLE_TEMPLATE_EDITOR=OFF -DENABLE_TEST=OFF \
    -DENABLE_DISCORD=OFF -DENABLE_INNOEXTRACT=OFF -DONNXRUNTIME_ROOT=/usr
JOBS="$(nproc)";if [ "$JOBS" -gt 20 ];then JOBS=20;fi
export NINJA_STATUS='[%f/%t | %p | ETA %E] '
echo "===== SERVER BUILD jobs=$JOBS ====="
cmake --build "$BUILD" --target vcmiclient vcmiserver --parallel "$JOBS"
STAGE="$(mktemp -d "$ROOT/programs/.r1c-server-bin-XXXXXXXX")"
for f in vcmiclient vcmiserver libvcmi.so;do cp -p --reflink=auto "$BIN/$f" "$STAGE/$f";done
nm -D --defined-only -C "$STAGE/libvcmi.so" > "$BASE/r1c-server-symbols.txt"
for symbol in checkpoint049VerifyShadow checkpointR1BLoad checkpointR1BPolicy;do
    grep -F "$symbol(" "$BASE/r1c-server-symbols.txt"
done
# std::string return type adds the GCC dual-ABI tag before '(' in nm -C output.
grep -E 'GameRandomizer::reseedCombat053(\[abi:cxx11\])?\(int\)
bash "$HERE/check_native039_systemort.sh" "$STAGE" "$STAGE" "$BASE/r1c-server-ldd"
strings "$STAGE/vcmiclient" > "$BASE/r1c-client.strings"
if grep -E 'R30.2 HUMAN CONTROL READY|VCMI_INTERACTIVE049_DIR' "$BASE/r1c-client.strings";then exit 1;fi
(cd "$STAGE" && sha256sum vcmiclient vcmiserver libvcmi.so > SHA256SUMS)
printf '%s\n' "$DOC_COMMIT" > "$STAGE/task-commit.txt"
mv -T --no-clobber "$STAGE" "$DEST"
test ! -e "$STAGE"
echo "NATIVE039_SERVER_BUILD_READY $DEST"
 "$BASE/r1c-server-symbols.txt"
for symbol in begin finish draw;do
    grep -F "CastleReseed053::$symbol(" "$BASE/r1c-server-symbols.txt"
done
echo "R1C_RESEED_SYMBOLS_OK"
bash "$HERE/check_native039_systemort.sh" "$STAGE" "$STAGE" "$BASE/r1c-server-ldd"
strings "$STAGE/vcmiclient" > "$BASE/r1c-client.strings"
if grep -E 'R30.2 HUMAN CONTROL READY|VCMI_INTERACTIVE049_DIR' "$BASE/r1c-client.strings";then exit 1;fi
(cd "$STAGE" && sha256sum vcmiclient vcmiserver libvcmi.so > SHA256SUMS)
printf '%s\n' "$DOC_COMMIT" > "$STAGE/task-commit.txt"
mv -T --no-clobber "$STAGE" "$DEST"
test ! -e "$STAGE"
echo "NATIVE039_SERVER_BUILD_READY $DEST"
