#!/usr/bin/env bash
set -euo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
OLD="$ROOT/programs/vcmi-gym026"
PY="$OLD/venv313/bin/python"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LAB="$ROOT/programs/vcmi-gym053-20261225-153210-219748"
GYM="$LAB/src"
VC="$GYM/vcmi"
BIN="$VC/rel/bin"
mkdir -p "$ROOT/logs" "$ROOT/archives"
LOG="$ROOT/logs/gym053-r2-build-$STAMP.log"
OUT="$ROOT/archives/gym053-r2-build-$STAMP.tar.gz"
PACK="$(mktemp -d "$ROOT/archives/.gym053-XXXXXXXX")"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    head -80 "$LOG" > "$PACK/build-head.log"
    tail -200 "$LOG" > "$PACK/build-tail.log"
    grep -Ei -C 3 'error:|fatal error|undefined reference|CMake Error|Traceback' "$LOG" | tail -150 > "$PACK/errors.log"
    printf '%s\n' "$LAB" > "$PACK/lab.txt"
    if [ -f "$LAB/qwen050-build.json" ];then cp "$LAB/qwen050-build.json" "$PACK/";fi
    if tar -czf "$OUT" -C "$PACK" . && gzip -t "$OUT";then
        ls -lh "$OUT";sha256sum "$OUT";echo "SEND THIS FILE: $OUT"
    else
        echo "Archive failed; preserved $PACK";exit 1
    fi
    echo "Research exit code: $rc";exit "$rc"
}
trap collect EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(
    set -euo pipefail
    free -h;df -h "$ROOT"
    test "$(df -Pk "$ROOT" | awk 'END{print $4}')" -ge $((160*1024*1024))
    test "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" -ge $((40*1024*1024))
    exec 8>"$ROOT/data/factions/castle/selfplay008/night.lock";flock -n 8
    exec 9>"$OLD/026C.lock";flock -n 9
    test "$(git -C "$OLD/src" rev-parse HEAD)" = 9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b
    test "$(git -C "$OLD/src/vcmi" rev-parse HEAD)" = d5b2e438f2096acf8d9a23002c5e41459c1419ad
    printf '%s  %s\n' 9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93 "$OLD/src/vcmi/rel/bin/libmlclient.so" | sha256sum -c -
    echo "===== REUSE PRIVATE R1 BUILD ====="
    test "$(realpath "$LAB")" = "$LAB"
    test -f "$VC/rel/CMakeCache.txt"
    test ! -e "$LAB/qwen050-build.json"
    test "$(git -C "$GYM" rev-parse HEAD)" = 9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b
    test "$(realpath "$VC/data")" = "$VC/data"
    for path in "$GYM" "$VC" "$GYM/vcmi_gym/connectors/pybind11";do
        test "$(git -C "$path" rev-parse --show-toplevel)" = "$path"
        gitdir="$(git -C "$path" rev-parse --absolute-git-dir)"
        case "$gitdir" in "$LAB"/*) ;; *) echo "Git metadata outside lab";exit 1;;esac
    done
    echo "===== PATCH RESEED053 R2 ====="
    "$PY" -m py_compile "$HERE/patch053r2.py" "$HERE/castle_reseed.py"
    "$PY" -c 'import sys;sys.path.insert(0,sys.argv[1]);import castle_reseed;castle_reseed.code();print("WORKER_TRANSFORM_OK")' "$HERE"
    "$PY" "$HERE/patch053r2.py" "$VC" --check
    "$PY" "$HERE/patch053r2.py" "$VC"
    git -C "$VC" diff --check;git -C "$VC" diff --stat
    echo "===== PRIVATE ENGINE BUILD ====="
    cmake -S "$VC" -B "$VC/rel" -G 'Unix Makefiles' -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_EXPORT_COMPILE_COMMANDS=OFF -DENABLE_CCACHE=OFF \
        -DENABLE_NULLKILLER2_AI=OFF -DENABLE_LAUNCHER=OFF -DENABLE_VIDEO=OFF \
        -DENABLE_DISCORD=OFF -DENABLE_TRANSLATIONS=OFF -DENABLE_EDITOR=OFF \
        -DENABLE_TEST=OFF -DENABLE_ML=ON -DENABLE_MMAI=ON
    cmake --build "$VC/rel" --parallel 20
    test -f "$BIN/libmlclient.so";test "$(realpath "$BIN/data")" = "$VC/data"
    echo "===== PRIVATE CONNECTOR BUILD ====="
    "$OLD/venv313/bin/cmake" -S "$GYM/vcmi_gym/connectors" -B "$GYM/vcmi_gym/connectors/rel" \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=OFF \
        -DPYBIND11_FINDPYTHON=ON "-DPython_EXECUTABLE=$PY" -DCMAKE_POLICY_DEFAULT_CMP0167=NEW
    "$OLD/venv313/bin/cmake" --build "$GYM/vcmi_gym/connectors/rel" --parallel 20
    export LD_LIBRARY_PATH="$BIN" PYTHONPATH="$GYM" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
    unset PYTHONHOME VCMIGYM_DEBUG
    for f in "$BIN/libmlclient.so" "$GYM/vcmi_gym/connectors/rel/"{connector_v13,connector_v15,exporter_v13,exporter_v15}.so;do
        test -f "$f";sha256sum "$f"
        deps="$(ldd "$f")";printf '%s\n' "$deps"
        if grep -F 'not found' <<< "$deps" || grep -F "$OLD/src/" <<< "$deps";then exit 1;fi
    done
    nm -D -C "$BIN/libvcmi.so" > "$LAB/exports.txt"
    grep -E 'CastleReseed053::|GameRandomizer::reseedCombat053' "$LAB/exports.txt" > "$PACK/reseed-exports.txt" || true
    for symbol in begin finish afterAction damageUnits draw;do
        grep -F "CastleReseed053::$symbol(" "$PACK/reseed-exports.txt"
    done
    ldd -r "$BIN/libmlclient.so" > "$PACK/relocations.txt" 2>&1
    if grep -E 'not found|undefined symbol' "$PACK/relocations.txt";then exit 1;fi
    echo "===== PRIVATE IMPORT WITHOUT WORKING SOURCE ====="
    bwrap --die-with-parent --unshare-pid --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp \
        --tmpfs "$OLD/src" --chdir "$GYM" -- "$PY" -c 'from pathlib import Path; import vcmi_gym; from vcmi_gym.connectors.rel import connector_v15,exporter_v15; from vcmi_gym.envs.v15 import pyconnector; assert Path.cwd() in Path(vcmi_gym.__file__).resolve().parents; print("RESEED053_PRIVATE_IMPORT_OK", connector_v15.__file__, exporter_v15.__file__)'
    "$PY" - "$LAB" "$HERE" <<'PY'
import hashlib,json,subprocess,sys
from pathlib import Path
lab,here=map(Path,sys.argv[1:])
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def head(p):return subprocess.check_output(['git','-C',str(p),'rev-parse','HEAD'],text=True).strip()
z=dict(gym_commit=head(lab/'src'),vcmi_commit=head(lab/'src/vcmi'),libmlclient_sha256=sha(lab/'src/vcmi/rel/bin/libmlclient.so'),patch_sha256=sha(here/'edits053.json'),r2_patch_sha256=sha(here/'edits053r2.json'),worker_sha256=sha(here/'castle_reseed.py'),status='R2_BUILT_IMPORT_ONLY')
(lab/'qwen050-build.json').write_text(json.dumps(z,indent=2)+'\n')
PY
    printf '%s  %s\n' 9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93 "$OLD/src/vcmi/rel/bin/libmlclient.so" | sha256sum -c -
    echo "GYM053_R2_BUILD_READY $LAB"
) 2>&1 | tee "$LOG"
