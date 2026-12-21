#!/usr/bin/env bash
# 026C: first isolated real battle with existing local game assets.
set -euo pipefail
test "$#" -eq 1
ROOT="$(realpath -e "$1")"
LAB="$ROOT/programs/vcmi-gym026"
GYM="$LAB/src"
VC="$GYM/vcmi"
BIN="$VC/rel/bin"
PY="$LAB/venv313/bin/python"
ASSETS="$ROOT/5f7a0bc/pilot017-20261220-202743-014304/input/Data"
SELF="$(cd "$(dirname "$0")" && pwd)"
stage=preflight
trap 'rc=$?; printf "\nRESULT stage=%s exit=%s\n" "$stage" "$rc"' EXIT
test "$(git -C "$GYM" rev-parse HEAD)" = 9cdfe841ba9aa6f72a9508ec0c2eafff97efd99b
test "$(git -C "$VC" rev-parse HEAD)" = d5b2e438f2096acf8d9a23002c5e41459c1419ad
test -x "$PY"
test -f "$BIN/libmlclient.so"
test -f "$ASSETS/H3bitmap.lod"
test -f "$ASSETS/H3sprite.lod"
test -f "$GYM/maps/gym/ml-mini.vmap"
test -d "$BIN/config"
test -d "$BIN/Mods"
test -x "$BIN/vcmiserver"
test "$(realpath -m "$BIN/data")" = "$VC/data"
# No overlapping runs: the upstream library changes cwd to a single bin/data.
exec 9>"$LAB/026C.lock"
flock -n 9 || { echo "Another 026C run is active"; exit 23; }
stage=resources
# Refuse to overwrite pre-existing unrelated game content.
DATA="$VC/data"
mkdir -p "$DATA/Data" "$DATA/Maps/gym" "$DATA/config"
for src in "$ASSETS"/*; do
    test -f "$src"
    dst="$DATA/Data/$(basename "$src")"
    if [[ -e "$dst" || -L "$dst" ]]; then
        test -f "$dst" && cmp -s "$src" "$dst"
    else
        cp --reflink=auto "$src" "$dst"
    fi
done
MAP="$DATA/Maps/gym/ml-mini.vmap"
if [[ -e "$MAP" ]]; then cmp -s "$MAP" "$GYM/maps/gym/ml-mini.vmap"; else cp "$GYM/maps/gym/ml-mini.vmap" "$MAP"; fi
# Use original ML configs on first run; retain settings written by the engine on retries.
for src in "$VC/ML/configs/"*.json; do
    dst="$DATA/config/$(basename "$src")"
    if [[ ! -e "$dst" ]]; then cp "$src" "$dst"; fi
done
test -f "$DATA/config/filesystem.json"
echo "=== Pilot resources ==="
sha256sum "$DATA/Data/H3bitmap.lod" "$DATA/Data/H3sprite.lod" "$MAP"
stage=battle
mkdir -p "$ROOT/data/gym026"
RUN="$(mktemp -d "$ROOT/data/gym026/026C-XXXXXXXX")"
echo "RUN_DIR=$RUN"
export LD_LIBRARY_PATH="$BIN" PYTHONNOUSERSITE=1 PYTHONPATH="$GYM"
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
unset PYTHONHOME VCMIGYM_DEBUG
# Isolate fallback XDG paths as well as the fork's actual data path.
export XDG_DATA_HOME="$RUN/xdg-data" XDG_CONFIG_HOME="$RUN/xdg-config" XDG_CACHE_HOME="$RUN/xdg-cache"
mkdir -p "$XDG_DATA_HOME" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
cd "$GYM"
set +e
timeout --kill-after=10s 240s "$PY" -u "$SELF/smoke.py" --out "$RUN/battle" --seed 271828 --max-steps 500
rc=$?
set -e
printf 'Process exit: %s\n' "$rc"
stage=report
test -f "$RUN/battle/result.json"
cat "$RUN/battle/result.json"
test "$rc" -eq 0
"$PY" - "$RUN/battle" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1])
r=json.loads((p/"result.json").read_text())
rows=[json.loads(s) for s in (p/"trace.jsonl").read_text().splitlines()]
d=[x for x in rows if x["event"]=="decision"]
t=[x for x in rows if x["event"]=="transition"]
assert len(d)==len(t)==r["steps"]>0
assert all(x["chosen"] in x["legal_ids"] for x in d)
assert all(x["step"]==y["step"] for x,y in zip(d,t))
assert r["status"]=="terminal",r["status"]
print("FIRST_BATTLE_OK",r["steps"],"legal decisions")
PY
stage=first_battle_ok
echo "FIRST_BATTLE_OK: real terminal battle, no training or replay claim."
