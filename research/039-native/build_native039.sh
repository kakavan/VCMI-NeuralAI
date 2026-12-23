#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$1" && pwd)"
HERE="$(cd "$(dirname "$0")" && pwd)"
OLD="/mnt/games/LinuxGames/vcmi/g001-ort132/src"
DEST="/mnt/games/LinuxGames/vcmi/castle-native039"
SRC="$DEST/src"
BUILD="$DEST/build"
REMOTE="$HOME/media_remote/mnt/pci1_hp/Projects/VCMI-NeuralAI"
WEIGHTS="$ROOT/models/CASTLE/G0031-B/weights.json"
SHA=0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd
PY=python3
command -v cmake >/dev/null
command -v ninja >/dev/null
"$PY" -c 'import numpy; print("NumPy",numpy.__version__)'
mountpoint -q /mnt/games
test -f "$ROOT/trainer021/trainer.py"
test "$(git -C "$OLD" rev-parse HEAD)" = 5f7a0bcededbbf955621cc11ca6fbaba3aeb191c
test "$(git -C "$OLD" hash-object config/creatures/castle.json)" = 1322c7fcf047f161887149f826da8b39710d1c8f
mkdir -p "$(dirname "$WEIGHTS")" "$DEST"
exec 9>"$DEST/native.lock"
flock -n 9
if [ ! -f "$WEIGHTS" ]; then
    MODEL="$REMOTE/data/factions/castle/progress036/exam-castle-r1-history/weights/g31/B/weights.json"
    if [ ! -f "$MODEL" ]; then
        MODEL=""
        for P in "$REMOTE"/data/factions/castle/selfplay008/*/G0031/B/weights.json; do
            if [ -f "$P" ] && printf '%s  %s\n' "$SHA" "$P" | sha256sum -c --status; then MODEL="$P"; break; fi
        done
    fi
    test -n "$MODEL"
    printf '%s  %s\n' "$SHA" "$MODEL" | sha256sum -c -
    cp "$MODEL" "$WEIGHTS"
fi
printf '%s  %s\n' "$SHA" "$WEIGHTS" | sha256sum -c -
echo "===== CHECK SAVED TWO-HERO FIELD CASE ====="
"$PY" - "$ROOT" <<'PYCODE'
import importlib.util
import sys
from pathlib import Path
td=Path(sys.argv[1])/'trainer021'
spec=importlib.util.spec_from_file_location('trainer021_preflight',td/'trainer.py')
trainer=importlib.util.module_from_spec(spec);spec.loader.exec_module(trainer)
found=[]
for key in trainer.REF:
    case=td/'cases'/key
    if not case.is_dir():continue
    _,a,b,h,k,t=map(int,(case/'start.args').read_text().split()[:6])
    if h>=0 and k>=0 and h==a and k==b and t<0:
        trainer.check(case);found.append(key)
if not found:raise SystemExit('No two-hero field case: do not build yet.')
print('CASTLE_CASES',','.join(found))
PYCODE
echo "===== SOURCE / WEIGHTS VERIFIED ====="
"$PY" -m py_compile "$HERE/patch_native039.py" "$HERE/play_native039.py"
if [ ! -d "$SRC" ]; then
    STAGE="$(mktemp -d "$DEST/source-XXXXXXXX")"
    cp -a --reflink=auto "$OLD/." "$STAGE/"
    mv -T "$STAGE" "$SRC"
fi
"$PY" "$HERE/patch_native039.py" --src "$SRC"
echo "===== CONFIGURE PRIVATE NATIVE CLIENT ====="
cmake -S "$SRC" -B "$BUILD" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_BUILD_RPATH_USE_ORIGIN=ON \
    -DENABLE_MMAI=ON -DENABLE_BATTLE_AI=ON -DENABLE_STUPID_AI=ON \
    -DENABLE_NULLKILLER2_AI=ON -DENABLE_SDL3=OFF -DENABLE_LAUNCHER=OFF \
    -DENABLE_EDITOR=OFF -DENABLE_TEMPLATE_EDITOR=OFF -DENABLE_TEST=OFF \
    -DENABLE_DISCORD=OFF -DENABLE_INNOEXTRACT=OFF -DONNXRUNTIME_ROOT=/usr
JOBS="$(nproc)"
if [ "$JOBS" -gt 20 ]; then JOBS=20; fi
export NINJA_STATUS='[%f/%t | %p | ETA %E] '
cmake --build "$BUILD" --parallel "$JOBS"
BIN="$BUILD/bin"
test -x "$BIN/vcmiclient"
test -x "$BIN/vcmiserver"
test -f "$BIN/libvcmi.so"
echo "===== NATIVE GRAPHICAL BATTLE ====="
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
"$PY" -u "$HERE/play_native039.py" --root "$ROOT" --bin "$BIN" --weights "$WEIGHTS"
