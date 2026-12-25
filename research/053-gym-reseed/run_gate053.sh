#!/usr/bin/env bash
# Technical gate only. No Qwen, no training, no mass search, no rebuild.
set -euo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
DOCS="$(git -C "$HERE" rev-parse --show-toplevel)"
OLD="$ROOT/programs/vcmi-gym026"
PY="$OLD/venv313/bin/python"
LAB="$ROOT/programs/vcmi-gym053-20261225-153210-219748"
REVIEW=00660aee7fbad862bbdfd49b1129eb51ed8b7d7a
QDOC="$ROOT/programs/qwen050-gate-00660ae-docs"
Q="$QDOC/research/050-qwen-rules"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="gym053-r2-$STAMP"
RUN_DIR="$ROOT/data/factions/castle/qwen050/$RUN"
mkdir -p "$ROOT/logs" "$ROOT/archives"
LOG="$ROOT/logs/gym053-r2-gate-$STAMP.log"
OUT="$ROOT/archives/gym053-r2-gate-$STAMP.tar.gz"
PACK="$(mktemp -d "$ROOT/archives/.gym053-gate-XXXXXXXX")"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    printf '%s\n' "$RUN_DIR" > "$PACK/run.txt"
    printf '%s\n' "$rc" > "$PACK/exit-code.txt"
    cp "$LOG" "$PACK/console.log"
    cp "$LAB/qwen050-build.json" "$PACK/" 
    "$PY" "$HERE/pack_gate053.py" "$RUN_DIR" "$PACK"
    local prc=$?
    if [ "$prc" != 0 ];then echo "Compact evidence collection failed: $prc" | tee "$PACK/pack-error.txt";rc=1;fi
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
    cd "$ROOT"
    free -h;df -h "$ROOT"
    test "$(df -Pk "$ROOT" | awk 'END{print $4}')" -ge $((160*1024*1024))
    test "$(awk '/^MemAvailable:/{print $2}' /proc/meminfo)" -ge $((40*1024*1024))
    printf '%s  %s\n' \
      9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93 "$OLD/src/vcmi/rel/bin/libmlclient.so" \
      5d55f8e47ba26c5aff6e7185d14af452443cacc716670429a0a2e44e1567efda "$LAB/src/vcmi/rel/bin/libmlclient.so" \
      49dacc21c6ab6f3033ff8b411a440ae6ee787be30ae76c22428e1cfe172c85fe "$HERE/edits053.json" \
      ab0810f51d1aa0f7f457809dc4a5c79358e8d5c462b89ab2f11aeea9afffae75 "$HERE/edits053r2.json" \
      07fb95a6db06fc5173c986898fa49ad41189608799c4d667561d2b22a51a1f2a "$HERE/castle_reseed.py" | sha256sum -c -
    "$PY" "$HERE/patch053r2.py" "$LAB/src/vcmi" --check | tee "$PACK/source-check.txt"
    grep -qx 'RESEED053_R2_CHANGED 0' "$PACK/source-check.txt"
    echo "===== PIN REVIEWER GATE ====="
    if [ "$(git -C "$DOCS" rev-parse --is-shallow-repository)" = true ];then
        git -C "$DOCS" fetch --unshallow origin experiment/qwen050
    else
        git -C "$DOCS" fetch origin experiment/qwen050
    fi
    git -C "$DOCS" cat-file -e "$REVIEW^{commit}"
    if [ ! -e "$QDOC" ];then git -C "$DOCS" worktree add --detach "$QDOC" "$REVIEW";fi
    test "$(git -C "$QDOC" rev-parse HEAD)" = "$REVIEW"
    git -C "$QDOC" diff --quiet HEAD
    export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
    unset CASTLE_RESEED CASTLE_RESEED_TURN CASTLE_RESEED_REQUEST PYTHONPATH PYTHONHOME LD_LIBRARY_PATH
    "$PY" -m py_compile "$HERE/pack_gate053.py" "$HERE/castle_reseed.py"
    "$PY" -c 'import sys;sys.path.insert(0,sys.argv[1]);import castle_reseed;castle_reseed.code();print("WORKER_TRANSFORM_OK")' "$HERE"
    echo "===== FREEZE POSITIONS (NO ALTERNATIVE OUTCOMES) ====="
    "$PY" -u "$Q/positions.py" --root "$ROOT" --run "$RUN" --count 100
    "$PY" - "$RUN_DIR" "$Q" <<'PY'
import hashlib,json,sys
from pathlib import Path
out,q=map(Path,sys.argv[1:])
sys.path.insert(0,str(q))
import check_reseed as G
positions=json.loads((out/'positions.json').read_text())
selected=G.pick(positions,6)
assert len(selected)==6 and sum(map(G.is_attack,selected))>=2
for p in selected:
    for team,path in p['models'].items():
        assert hashlib.file_digest(open(path,'rb'),'sha256').hexdigest()==p['model_sha256'][team], 'continuation model hash'
(out/'gate-positions.json').write_text(json.dumps(selected,indent=2)+'\n')
print('GATE_POSITIONS', [(p['id'],p['turn'],p['baseline']) for p in selected],flush=True)
PY
    echo "===== 36 CONTROL BATTLES ====="
    "$PY" -u "$Q/check_reseed.py" --root "$ROOT" --run "$RUN" --script "$HERE/castle_reseed.py" --gym-lab "$LAB" --positions 6 --workers 8
    printf '%s  %s\n' 9cfc966e21b7e8dff29b4258f2fc178bb28dd8b278575cbdaa170fc30dceba93 "$OLD/src/vcmi/rel/bin/libmlclient.so" | sha256sum -c -
    echo "GYM053_RESEED_GATE_PASS $RUN_DIR"
) 2>&1 | tee "$LOG"
