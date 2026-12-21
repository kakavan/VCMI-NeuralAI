#!/usr/bin/env bash
# 0.2.6A: prepare and build pinned upstream environment, not the existing game.
set -euo pipefail
export GIT_TERMINAL_PROMPT=0 GIT_PAGER=cat PAGER=cat
test "$#" -eq 2
ROOT="$(realpath -e "$1")"
MODE="$2"
case "$MODE" in --prepare|--build) ;; *) echo "Use --prepare or --build" >&2; exit 2;; esac
LAB="$ROOT/programs/vcmi-gym026"
GYM="$LAB/src"
GREF=9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b
VREF=d5b2e438f2096acf8d9a23002c5e41459c1419ad
PREF=a2e59f0e7065404b44dfe92a28aca47ba1378dc4
URL=https://github.com/smanolloff/vcmi-gym.git
stage=preflight
trap 'rc=$?; printf "\nRESULT stage=%s exit=%s\n" "$stage" "$rc"' EXIT
mkdir -p "$LAB"
echo "=== Host and tools ==="
date -u +%FT%TZ
uname -smr
nproc
free -h
df -h "$LAB"
for tool in git cmake c++ python3; do
    command -v "$tool"
    "$tool" --version | sed -n '1p'
done
if command -v pkg-config >/dev/null; then
    for p in sdl2 SDL2_image SDL2_mixer SDL2_ttf libavformat libswscale libtbb sqlite3 luajit minizip; do
        printf '%s: ' "$p"; pkg-config --modversion "$p" 2>/dev/null || echo "not found via pkg-config"
    done
fi
echo "=== Source checkout ==="
stage=checkout
if [[ ! -e "$GYM" ]]; then
    git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 clone --no-checkout --progress "$URL" "$GYM"
    git -C "$GYM" checkout --detach "$GREF"
else
    test "$(git -C "$GYM" remote get-url origin)" = "$URL"
    test "$(git -C "$GYM" rev-parse HEAD)" = "$GREF"
    test -z "$(git -C "$GYM" status --porcelain --untracked-files=no --ignore-submodules=all)"
fi
test "$(git -C "$GYM" rev-parse HEAD)" = "$GREF"
git -C "$GYM" -c url.https://github.com/.insteadOf=git@github.com: \
    -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 \
    submodule update --init --progress -- vcmi vcmi_gym/connectors/pybind11
test "$(git -C "$GYM/vcmi" rev-parse HEAD)" = "$VREF"
test "$(git -C "$GYM/vcmi_gym/connectors/pybind11" rev-parse HEAD)" = "$PREF"
test -z "$(git -C "$GYM/vcmi" status --porcelain --untracked-files=no --ignore-submodules=all)"
git -C "$GYM/vcmi" -c url.https://github.com/.insteadOf=git@github.com: \
    -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=60 \
    submodule update --init --recursive --progress
git -C "$GYM" submodule status
git -C "$GYM/vcmi" submodule status --recursive
stage=inventory
echo "=== Existing local resources (read-only inventory) ==="
if [[ -d "$ROOT/5f7a0bc" ]]; then
    find "$ROOT/5f7a0bc" -maxdepth 6 \( -name CMakeCache.txt -o -iname H3bitmap.lod -o -iname H3sprite.lod -o -name libonnxruntime.so -o -name libmlclient.so \) -print
    while IFS= read -r -d '' cache; do
        echo "Cache: $cache"
        grep -E '^(ONNXRUNTIME_ROOT|ONNXRUNTIME_INCLUDE_DIR|ONNXRUNTIME_LIBRARY|ONNXRuntime_DIR|CMAKE_CXX_COMPILER|CMAKE_BUILD_TYPE):' "$cache" || true
    done < <(find "$ROOT/5f7a0bc" -maxdepth 6 -name CMakeCache.txt -print0)
fi
if [[ -d "$HOME/.local/share/vcmi" ]]; then
    find "$HOME/.local/share/vcmi" -maxdepth 3 -iname '*.lod' -printf '%p %s bytes\n' | head -n 40 || true
fi
echo "=== Upstream ML build flags ==="
sed -n '/^vastai-build:/,$p' "$GYM/vcmi/Makefile"
if [[ "$MODE" == --prepare ]]; then
    stage=prepared
    echo "PREPARED: no build performed"
    exit 0
fi
stage=configure
# Use optional existing ONNX installation, no system package changes.
set +u
onnx="$ONNXRUNTIME_ROOT"
set -u
if [[ -z "$onnx" && -d /opt/onnxruntime ]]; then onnx=/opt/onnxruntime; fi
if [[ -n "$onnx" ]]; then
    test -d "$onnx"
    set -- "-DONNXRUNTIME_ROOT=$onnx"
else
    set --
    echo "No explicit ONNXRUNTIME_ROOT; CMake will attempt discovery."
fi
cmake -S "$GYM/vcmi" -B "$GYM/vcmi/rel" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=OFF -DENABLE_CCACHE=OFF \
    -DENABLE_NULLKILLER2_AI=OFF -DENABLE_LAUNCHER=OFF \
    -DENABLE_VIDEO=OFF -DENABLE_DISCORD=OFF -DENABLE_TRANSLATIONS=OFF \
    -DENABLE_EDITOR=OFF -DENABLE_TEST=OFF -DENABLE_ML=ON -DENABLE_MMAI=ON "$@"
stage=build
echo "=== Building with up to 20 parallel jobs ==="
cmake --build "$GYM/vcmi/rel" --parallel 20
stage=check_mlclient
test -f "$GYM/vcmi/rel/bin/libmlclient.so"
ls -lh "$GYM/vcmi/rel/bin/libmlclient.so"
deps="$(ldd "$GYM/vcmi/rel/bin/libmlclient.so")"
printf '%s\n' "$deps"
if grep -q 'not found' <<< "$deps"; then
    echo "ML client has unresolved runtime dependencies" >&2; exit 1
fi
stage=engine_built
echo "ENGINE_BUILT: connector, data isolation and real battles are next; no training yet."
