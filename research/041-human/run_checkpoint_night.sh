#!/usr/bin/env bash
# One sequential campaign, one compact archive for the entire campaign.
set -euo pipefail
exec </dev/null
ROOT="/mnt/pci1_hp/Projects/VCMI-NeuralAI"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/programs/vcmi-gym026/venv313/bin/python"
REVIEW="$ROOT/programs/qwen050-night-r1-docs"
COMMIT=91c2aa8e48bf424ceabec14520a1246ad65ea249
cd "$ROOT"
mkdir -p logs archives data/factions/castle/progress036
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
LOG="$ROOT/logs/checkpoint-night-$STAMP.log"
GATE="$ROOT/castle-checkpoint-search-r1a/20261224-234626-28303/report.json"
R1A_ARCHIVE="$ROOT/archives/checkpoint-search-r1a-20261224-234626-28303.tar.gz"
OUT="$ROOT/archives/checkpoint-night-$STAMP.tar.gz"
RUN="$ROOT/data/factions/castle/progress036/night-r1-$STAMP"
PACK="$(mktemp -d "$ROOT/archives/.checkpoint-night-XXXXXXXX")"
exec 9>"$ROOT/data/factions/castle/progress036/night-r1.lock"
flock -n 9
collect() {
    local rc=$?
    trap - EXIT
    set +e
    cp "$LOG" "$PACK/launch.log"
    if [ -f "$GATE" ]; then cp "$GATE" "$PACK/r1a-report.json"; fi
    for name in night-report.json inputs.json selection.json warm-cold.json exam-screen/report.json exam-screen/manifest.json holdout-holdout/report.json holdout-holdout/manifest.json; do
        if [ -f "$RUN/$name" ]; then mkdir -p "$PACK/$(dirname "$name")"; cp "$RUN/$name" "$PACK/$name"; fi
    done
    if [ -d "$RUN/pairs" ]; then
        for f in "$RUN"/pairs/*/candidate.json; do
            [ -f "$f" ] || continue
            mkdir -p "$PACK/pairs/$(basename "$(dirname "$f")")"
            cp "$f" "$PACK/pairs/$(basename "$(dirname "$f")")/"
        done
    fi
    tar -czf "$OUT" -C "$PACK" .
    if [ -f "$OUT" ] && gzip -t "$OUT"; then
        ls -lh "$OUT";sha256sum "$OUT";echo "SEND THIS FILE: $OUT"
    else
        echo "Archive failed; preserved $PACK";exit 1
    fi
    echo "Research exit code: $rc"
    exit "$rc"
}
trap collect EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
(
    set -euo pipefail
    git -C "$HERE" rev-parse HEAD
    echo "===== SERVER PREFLIGHT ====="
    free -h
    df -h "$ROOT"
    df -i "$ROOT"
    ps -eo pid,comm,rss,%mem,%cpu --sort=-rss | head -20 || true
    available_kib=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
    test "$available_kib" -ge $((24*1024*1024)) || { echo "Need 24 GiB available for night campaign"; exit 1; }
    echo "===== TEST NIGHT SELECTION ====="
    "$PY" -m py_compile "$HERE/night_models.py" "$HERE/night_rank.py"
    "$PY" "$HERE/test_night_rank.py" -v
    # Fail before any battle if selfplay or Gym is still in use.
    flock -n "$ROOT/data/factions/castle/selfplay008/night.lock" -c true
    flock -n "$ROOT/programs/vcmi-gym026/026C.lock" -c true
    echo "===== REUSE AUDITED R1A PASS (NO REPLAY) ====="
    printf '%s  %s\n' 'da4781261876760f4fa4357be39adf0485a7a4da3d8a7b3e2face5e056e29c03' "$GATE" | sha256sum -c -
    printf '%s  %s\n' 'ab054f63d69c61c584aeffb443f7f2d1a65aca2e58bface054764880534eddd4' "$R1A_ARCHIVE" | sha256sum -c -
    echo "===== PREPARE REVIEWER CODE ====="
    if [ ! -d "$REVIEW/.git" ]; then
        git clone --depth 1 --single-branch --branch experiment/qwen050 https://github.com/kakavan/VCMI-NeuralAI.git "$REVIEW"
    fi
    if ! git -C "$REVIEW" cat-file -e "$COMMIT^{commit}"; then git -C "$REVIEW" fetch --depth 1 origin "$COMMIT"; fi
    git -C "$REVIEW" checkout --detach "$COMMIT"
    echo "===== STAGES 2-4: TRAIN, SCREEN, HOLDOUT ====="
    "$PY" -u "$HERE/night_models.py" --root "$ROOT" --review "$REVIEW" --out "$RUN" --gate "$GATE"
) 2>&1 | tee "$LOG"
