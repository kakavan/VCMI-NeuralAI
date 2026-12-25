#!/usr/bin/env bash
set -euo pipefail
exec </dev/null
ROOT=/mnt/pci1_hp/Projects/VCMI-NeuralAI
HERE="$(cd "$(dirname "$0")" && pwd)"
REVIEW="$ROOT/programs/qwen050-night-r1-docs"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
cd "$ROOT"
mkdir -p logs archives data/factions/castle/progress036
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
RUN="$ROOT/data/factions/castle/progress036/champion052-$STAMP"
LOG="$ROOT/logs/champion052-$STAMP.log"
OUT="$ROOT/archives/champion052-$STAMP.tar.gz"
PACK="$(mktemp -d "$ROOT/archives/.champion052-XXXXXXXX")"
collect() {
    local rc=$?
    trap - EXIT
    set +e
    cp "$LOG" "$PACK/launch.log"
    for name in summary.json holdout-champion052/report.json holdout-champion052/manifest.json; do
        if [ -f "$RUN/$name" ]; then mkdir -p "$PACK/$(dirname "$name")"; cp "$RUN/$name" "$PACK/$name"; fi
    done
    if [ "$rc" -ne 0 ] && [ -d "$RUN/holdout-champion052/battles" ]; then
        for f in "$RUN"/holdout-champion052/battles/*; do
            [ -d "$f" ] || continue
            if [ ! -f "$f/lifecycle.json" ]; then
                [ ! -f "$f/process.log" ] || { echo "===== $(basename "$f") ====="; tail -60 "$f/process.log"; }
            fi
        done > "$PACK/failed-workers.txt"
    fi
    if tar -czf "$OUT" -C "$PACK" . && gzip -t "$OUT"; then
        ls -lh "$OUT"; sha256sum "$OUT"; echo "SEND THIS FILE: $OUT"
    else
        echo "Archive failed; preserved $PACK"; exit 1
    fi
    echo "Research exit code: $rc"
    exit "$rc"
}
trap collect EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(
    set -euo pipefail
    echo "===== RESOURCES ====="
    free -h; df -h "$ROOT"
    echo "===== GYM RESEED SOURCE/BUILD PROBE (READ ONLY) ====="
    G="$ROOT/programs/vcmi-gym026/src"
    VC="$G/vcmi"
    {
        git -C "$G" rev-parse HEAD
        git -C "$VC" rev-parse HEAD
        git -C "$G" status --porcelain --untracked-files=no
        git -C "$VC" status --porcelain --untracked-files=no
        printf 'Build directory: '; readlink -f "$VC/rel"
        sha256sum "$VC/rel/bin/libmlclient.so"
        files=(lib/callback/GameRandomizer.h lib/callback/GameRandomizer.cpp lib/CRandomGenerator.h lib/CRandomGenerator.cpp server/battles/BattleProcessor.cpp server/battles/BattleActionProcessor.cpp server/battles/BattleFlowProcessor.cpp server/CGameHandler.h ML/MLClient.cpp)
        for f in "${files[@]}"; do sha256sum "$VC/$f"; done
        echo '===== LOCAL DIFF OF RELEVANT SOURCES ====='
        git -C "$VC" diff HEAD -- "${files[@]}"
        echo '===== CMAKE BUILD OPTIONS ====='
        grep -E '^(CMAKE_(HOME_DIRECTORY|BUILD_TYPE|CXX_COMPILER|C_COMPILER|GENERATOR|MAKE_PROGRAM|CXX_FLAGS|PREFIX_PATH)|ENABLE_[^:]+|BUILD_[^:]+|PYTHON[^:]*|Python[^:]*|[^:]*ONNX[^:]*):' "$VC/rel/CMakeCache.txt" || true
        echo '===== NINJA TARGETS ====='
        ninja -C "$VC/rel" -t targets all | grep -E '^(mlclient|vcmiservercommon|vcmiMain|bin/libmlclient\.so|bin/libvcmi\.so):' || true
        echo '===== CONNECTOR BINARIES ====='
        find "$G/vcmi_gym/connectors" -type f -name '*.so' -exec sha256sum {} +
    } > "$PACK/gym-reseed-probe.txt" 2>&1
    echo "GYM_RESEED_PROBE_SAVED"
    echo "===== TEST CHAMPION052 ====="
    "$PY" -m py_compile "$HERE/champion052.py" "$HERE/test_champion052.py"
    "$PY" "$HERE/test_champion052.py" -v
    echo "===== INDEPENDENT A EXAM ====="
    export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
    "$PY" -u "$HERE/champion052.py" --root "$ROOT" --review "$REVIEW" --out "$RUN"
) 2>&1 | tee "$LOG"
