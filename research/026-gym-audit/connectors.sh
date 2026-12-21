#!/usr/bin/env bash
# 0.2.6B: build pinned Python connectors in separate environment.
set -euo pipefail
export GIT_PAGER=cat PAGER=cat PYTHONNOUSERSITE=1
unset PYTHONPATH PYTHONHOME VCMIGYM_DEBUG
test "$#" -eq 1
ROOT="$(realpath -e "$1")"
LAB="$ROOT/programs/vcmi-gym026"
GYM="$LAB/src"
VENV="$LAB/venv313"
BIN="$GYM/vcmi/rel/bin"
stage=preflight
trap 'rc=$?; printf "\nRESULT stage=%s exit=%s\n" "$stage" "$rc"' EXIT
test "$(git -C "$GYM" rev-parse HEAD)" = 9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b
test "$(git -C "$GYM/vcmi" rev-parse HEAD)" = d5b2e438f2096acf8d9a23002c5e41459c1419ad
test "$(git -C "$GYM/vcmi_gym/connectors/pybind11" rev-parse HEAD)" = a2e59f0e7065404b44dfe92a28aca47ba1378dc4
test -f "$BIN/libmlclient.so"
sha256sum "$BIN/libmlclient.so"
stage=python
if [[ ! -x "$VENV/bin/python" ]]; then
    if command -v python3.13 >/dev/null; then
        python3.13 -m venv "$VENV"
    elif command -v uv >/dev/null; then
        export UV_PYTHON_INSTALL_DIR="$LAB/python"
        export UV_CACHE_DIR="$LAB/uv-cache"
        uv python install 3.13
        uv venv --seed --python 3.13 "$VENV"
    else
        echo "Python 3.13 and uv not found. Stop: send this log; do not change system Python." >&2
        exit 20
    fi
fi
PY="$VENV/bin/python"
"$PY" -c 'import sys; assert sys.version_info[:2]==(3,13); print(sys.version)'
stage=python_deps
# Minimal runtime only; no torch, W&B, AWS or CUDA packages.
# Use the upstream pinned CPU requirement versions for direct dependencies.
"$PY" -m pip --disable-pip-version-check install --only-binary=:all: \
    cmake==3.31.10 numpy==2.5.0 gymnasium==1.3.0
"$PY" -m pip check
"$PY" -m pip freeze
stage=configure_connectors
source "$VENV/bin/activate"
"$VENV/bin/cmake" -S "$GYM/vcmi_gym/connectors" -B "$GYM/vcmi_gym/connectors/rel" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_EXPORT_COMPILE_COMMANDS=OFF \
    -DPYBIND11_FINDPYTHON=ON "-DPython_EXECUTABLE=$PY" \
    -DCMAKE_POLICY_DEFAULT_CMP0167=NEW
stage=build_connectors
"$VENV/bin/cmake" --build "$GYM/vcmi_gym/connectors/rel" --parallel 20
stage=link_check
for name in connector_v13 exporter_v13 connector_v15 exporter_v15; do
    f="$GYM/vcmi_gym/connectors/rel/$name.so"
    if [[ ! -f "$f" ]]; then
        echo "Module $name.so not found"; exit 21
    fi
    sha256sum "$f"
    deps="$(ldd "$f")"
    if grep -q 'not found' <<< "$deps"; then printf '%s\n' "$deps"; exit 22; fi
done
stage=import_check
cd "$GYM"
export LD_LIBRARY_PATH="$BIN"
# Import checks only: no game process or game-resource changes.
timeout 60 "$PY" -u - <<'PY'
import sys
import numpy
import gymnasium
import vcmi_gym
from vcmi_gym.connectors.rel import connector_v13, connector_v15, exporter_v13, exporter_v15
from vcmi_gym.envs.v15 import pyconnector
vcmi_gym.register_envs()
assert "VCMI-v15" in gymnasium.envs.registration.registry
assert "VCMI-v13" in gymnasium.envs.registration.registry
assert {"Global","Player","Unit","Hex","Action"} <= set(pyconnector.NODE_TYPES)
assert {"DEFEND","WAIT"} <= set(pyconnector.ACTION_TYPES)
print("Python:",sys.version)
print("NumPy:",numpy.__version__,"Gymnasium:",gymnasium.__version__)
print("Node types:",list(pyconnector.NODE_TYPES))
print("Action types:",pyconnector.ACTION_TYPES)
print("Maximum rounds:",pyconnector.MAX_ROUNDS)
print("CONNECTOR_IMPORT_OK")
PY
stage=resource_inventory
echo "=== Existing original resources (read only) ==="
find "$ROOT/5f7a0bc/pilot017-20261220-202743-014304/input" -maxdepth 2 -type f -printf '%P %s bytes\n' | sort | sed -n '1,100p'
echo "=== Gym maps and ML configurations ==="
find "$GYM/maps/gym" -maxdepth 3 -type f -name '*.vmap' | sort | sed -n '1,50p'
find "$GYM/vcmi/ML/configs" -maxdepth 1 -type f -printf '%f\n' | sort
stage=connectors_ready
echo "CONNECTORS_READY: native modules imported, no battles launched yet."
