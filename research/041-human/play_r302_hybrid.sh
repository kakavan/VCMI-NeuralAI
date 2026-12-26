#!/usr/bin/env bash
# Launch experimental RANGED-H1 using confirmed R30.2 engine and frozen B.
set -Eeuo pipefail
ROOT="$HOME/Projects/VCMI-NeuralAI"
DOCS="$ROOT/programs/vcmi-replay042-docs"
HERE="$DOCS/research/trainer"
BIN="/mnt/games/LinuxGames/vcmi/castle-native039/checkpoint049-r30.2/bin"
REMOTE="$HOME/media_remote/mnt/pci1_hp/Projects/VCMI-NeuralAI"
CANDIDATES="$REMOTE/data/factions/castle/tactic002/20261225-215545-323811/candidate"
MODEL_ID="${1:-RANGED-H1}"
HYBRID_DIR="$(cd "$(dirname "$0")" && pwd)"
case "$MODEL_ID" in
    RANGED-H1|RANGED-H1-C|RANGED-H1-CS) SHA=d566d42c45f0e55c05ce89814dfb33941abb4bbc1ca1f091c639200728ad6d1e; SRC="$CANDIDATES/B/weights.json";;
    *) echo "Use RANGED-H1, RANGED-H1-C or RANGED-H1-CS"; exit 2;;
esac
MODEL="$ROOT/models/CASTLE/TACTIC002-B/weights.json"
ARCHIVE="$ROOT/archives/castle-native039-20261223-162913-b2548f.tar.gz"
mkdir -p "$ROOT/logs" "$ROOT/archives"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint049-r30.2-$MODEL_ID-$STAMP.log"
OUT="$ROOT/archives/checkpoint049-r30.2-$MODEL_ID-$STAMP.tar.gz"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    if ! python3 "$HYBRID_DIR/pack_hybrid_r302.py" "$ROOT" "$LOG" "$OUT" --exit-code "$rc";then
        echo "Evidence collector failed; preserving launch log"
        tar -czf "$OUT" -C "$ROOT" "logs/$(basename "$LOG")" || exit 1
        rc=1
    fi
    gzip -t "$OUT" || exit 1
    sha256sum "$OUT"
    if [ "$(stat -c %s "$OUT")" -gt 20971520 ];then
        split -b 20M -d -a 3 "$OUT" "$OUT.part-" || exit 1
        (cd "$(dirname "$OUT")" && FILE="$(basename "$OUT")" && sha256sum "$FILE" "$FILE".part-* > "$FILE.sha256") || exit 1
        echo "SEND ALL PARTS AND CHECKSUM: $OUT.part-* $OUT.sha256"
    else
        echo "SEND THIS FILE: $OUT"
    fi
    exit "$rc"
}
trap collect EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(
    set -Eeuo pipefail
    cd "$ROOT"
    test "$(git -C "$DOCS" rev-parse HEAD)" = be2e5c1d083bd64960b14426db1858fd54e6951e
    git -C "$DOCS" diff --quiet HEAD
    test "$(git -C "$DOCS" hash-object "$HERE/event049.py")" = b96a27740787648df5bb4f03ce3d35f1740e4f13
    test -f "$ARCHIVE"
    test -x "$BIN/vcmiclient"
    test -x "$BIN/vcmiserver"
    printf '%s  %s\n' \
      b85c6d1c0e9370bbe7386bfe00bd63a1afce08064e078921e8134c38f68a8783 "$BIN/vcmiclient" \
      8bded5388f03910e396161cb4bdca8f9c92d548a2e26ff4838b3cb1b21ef4bd6 "$BIN/vcmiserver" \
      d9c129e75c0a0a055a247135b4cb9f964693de3695861f1fac6b8ed52d6f8d31 "$BIN/libvcmi.so" | sha256sum -c -
    exec 9>"$ROOT/.trainer049-model.lock";flock -n 9
    mkdir -p "$(dirname "$MODEL")"
    if [ ! -e "$MODEL" ];then
        test -n "$SRC" && test -f "$SRC" || { echo "Missing model: $MODEL (server source: $SRC)";exit 1; }
        printf '%s  %s\n' "$SHA" "$SRC" | sha256sum -c -
        TMP="$(mktemp "$(dirname "$MODEL")/.weights-XXXXXXXX")"
        cp "$SRC" "$TMP"
        printf '%s  %s\n' "$SHA" "$TMP" | sha256sum -c -
        mv -T --no-clobber "$TMP" "$MODEL"
        test ! -e "$TMP"
    fi
    printf '%s  %s\n' "$SHA" "$MODEL" | sha256sum -c -
    export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
    python3 "$HYBRID_DIR/test_hybrid_r302.py" -v
    python3 -u - "$HERE/event049.py" "$ROOT" "$BIN" "$ARCHIVE" "$MODEL" "$SHA" "$MODEL_ID" "$HYBRID_DIR" <<'PY'
import hashlib,sys
from pathlib import Path
src,root,binpath,archive,weight=map(Path,sys.argv[1:6])
sha,model_id,hybrid_dir=sys.argv[6:9]
raw=src.read_bytes()
if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()!='b96a27740787648df5bb4f03ce3d35f1740e4f13':
    raise ValueError('event049 source pin')
text=raw.decode()
def once(a,b):
    global text
    if text.count(a)!=1:raise ValueError('event049 anchor: '+a)
    text=text.replace(a,b,1)
once('from free049 import terminal, check_ai, MODEL_SHA, NATIVE_COMMIT',
     'from free049 import terminal, check_ai, NATIVE_COMMIT\nMODEL_SHA='+repr(sha))
once("weight=root/'models/CASTLE/G0031-B/weights.json'","weight=Path("+repr(str(weight))+")")
once("policy='G0031-B'","policy="+repr(model_id))
once("report.update(client_pid=proc.pid,model_sha256=MODEL_SHA)",
     "report.update(client_pid=proc.pid,model_sha256=MODEL_SHA,model_id="+repr(model_id)+",native_policy='RANGED-H1',exam_engine_parity_verified=False)")
once("        model=P.load(weight);need(model['MOVE'][0].shape[0]==901,'feature width')",
     "        model=P.load(weight);need(model['MOVE'][0].shape[0]==901,'feature width')\n        report.update(model_id="+repr(model_id)+",model_sha256=MODEL_SHA)")
once("            chosen,evidence=P.select(q,(bridge/f'render-{serial}.txt').read_text(),logical.decode(),model)",
     "            from hybrid_r302 import select as hybrid_select\n            chosen,evidence=hybrid_select(P,q,(bridge/f'render-{serial}.txt').read_text(),logical.decode(),model,selected_records,"+repr(model_id)+")")
sys.path.insert(0,hybrid_dir)
sys.path.insert(0,str(src.parent))
sys.argv=[str(src),'--root',str(root),'--bin',str(binpath),'--archive',str(archive)]
print('TRAINER049_R30.2_MODEL',model_id,sha,flush=True)
exec(compile(text,str(src),'exec'),{'__name__':'__main__','__file__':str(src)})
PY
) 2>&1 | tee "$LOG"
