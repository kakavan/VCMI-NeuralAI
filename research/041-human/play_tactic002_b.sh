#!/usr/bin/env bash
# Run on the graphical main PC, not the research server. No compilation.
set -Eeuo pipefail
ROOT="$HOME/Projects/VCMI-NeuralAI"
DOCS="$ROOT/programs/vcmi-native039-docs"
NATIVE="$DOCS/research/039-native/play_native039.py"
DEST="/mnt/games/LinuxGames/vcmi/castle-native039"
BIN="$DEST/build/bin"
REMOTE="$HOME/media_remote/mnt/pci1_hp/Projects/VCMI-NeuralAI"
SRC="$REMOTE/data/factions/castle/tactic002/20261225-215545-323811/candidate/B/weights.json"
MODEL="$ROOT/models/CASTLE/TACTIC002-B/weights.json"
SHA=d566d42c45f0e55c05ce89814dfb33941abb4bbc1ca1f091c639200728ad6d1e
mountpoint -q /mnt/games
test -x "$BIN/vcmiclient"
test -x "$BIN/vcmiserver"
test -f "$BIN/libvcmi.so"
test -f "$ROOT/trainer021/trainer.py"
test -f "$NATIVE"
test "$(git -C "$DOCS" hash-object "$NATIVE")" = 10830229a12312734c8df96983b279f2cc78ce8d
git -C "$DOCS" diff --quiet HEAD -- research/039-native research/036-progress research/035-castle research/033-learning research/026-gym-audit
python3 -c 'import numpy; print("NumPy",numpy.__version__)'
mkdir -p "$(dirname "$MODEL")" "$ROOT/logs"
exec 9>"$DEST/native.lock"
flock -n 9 || { echo "Native039 is busy"; exit 1; }
if [ ! -e "$MODEL" ]; then
    test -f "$SRC" || { echo "Missing server model: $SRC"; exit 1; }
    printf '%s  %s\n' "$SHA" "$SRC" | sha256sum -c -
    TMP="$(mktemp "$(dirname "$MODEL")/.weights-XXXXXXXX")"
    cp "$SRC" "$TMP"
    printf '%s  %s\n' "$SHA" "$TMP" | sha256sum -c -
    mv -T --no-clobber "$TMP" "$MODEL"
    test ! -e "$TMP"
fi
printf '%s  %s\n' "$SHA" "$MODEL" | sha256sum -c -
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
LOG="$ROOT/logs/play-tactic002-B-$(date +%Y%m%d-%H%M%S)-$$.log"
python3 -u - "$NATIVE" "$ROOT" "$BIN" "$MODEL" "$SHA" 2>&1 <<'PY' | tee "$LOG"
import hashlib,os,sys
from pathlib import Path
src,root,binpath,weights=map(Path,sys.argv[1:5])
newsha=sys.argv[5]
raw=src.read_bytes()
assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=='10830229a12312734c8df96983b279f2cc78ce8d'
text=raw.decode()
def once(a,b):
    global text
    if text.count(a)!=1:raise RuntimeError('Native039 anchor mismatch: '+a)
    text=text.replace(a,b,1)
once("SHA='0c471bc85ff9c0cbac2c7ac62a34c478faf4d49885fe05aef1feb03d8f2db1bd'","SHA='"+newsha+"'")
once("'G0031 B hash'","'TACTIC002 B hash'")
once("candidate='G0031 B'","candidate='TACTIC002 B'")
once("run=root/'castle-native039'/trainer.stamp()","run=root/'castle-tactic002-B'/trainer.stamp()")
once("    print('CASTLE_NATIVE_SESSION',run,'source case',key,flush=True)",
     "    report.update(native_policy='greedy005',exam_engine_parity_verified=False,engine_sha256={k:digest(binary/k) for k in ('vcmiclient','vcmiserver','libvcmi.so')})\n    print('CASTLE_NATIVE_SESSION',run,'source case',key,'TACTIC002 B',flush=True)")
once("archive=archives/f'castle-native039-{run.name}.tar.gz'","archive=archives/f'castle-tactic002-B-{run.name}.tar.gz'")
once("for name in ('report.json','bridge'):","for name in ('report.json','bridge','weights.json'):")
# Do not inherit any headless/dual/checkpoint experimental switches.
for k in list(os.environ):
    if k.startswith(('VCMI_CASTLE','VCMI_CHECKPOINT','VCMI_R1B','CASTLE_RESEED')):
        os.environ.pop(k,None)
sys.path.insert(0,str(src.parent))
sys.argv=[str(src),'--root',str(root),'--bin',str(binpath),'--weights',str(weights)]
print('TACTIC002_B_GUI_START',weights,flush=True)
exec(compile(text,str(src),'exec'),{'__name__':'__main__','__file__':str(src)})
PY
echo "Launcher log: $LOG"
