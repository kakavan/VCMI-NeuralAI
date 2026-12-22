#!/usr/bin/env bash
set -euo pipefail
cd /mnt/pci1_hp/Projects/VCMI-NeuralAI
D="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$PWD/programs/vcmi-gym026/venv313/bin/python"
GYM="$PWD/programs/vcmi-gym026/src"
mkdir -p logs
LOG="$PWD/logs/vcmi-night031-$(date +%Y%m%d-%H%M%S)-$$.log"
echo "LOG=$LOG"
(
    test -s data/night029/next-seed.json || { echo "Не найден курсор NIGHT030"; exit 1; }
    cat data/night029/next-seed.json
    if [[ -e data/night029/STOP ]]; then echo "Обнаружен STOP. Запуск отменён"; exit 1; fi
    "$PY" -m py_compile "$D/NIGHT031-runner.py" "$D/night031.py" "$D/night_policy031.py"
    (cd "$D"; "$PY" -m unittest -q test_night_policy029 test_night_quarantine029 test_night_quarantine_r2_029 test_night_control029 test_night030 test_night031)
    old=data/night029/20261221T232415Z-1501447/batch-000010
    for id in 2900259 2900263; do
        if [[ -d "$old/seed-$id" ]]; then
            "$PY" "$D/night031.py" "$old/seed-$id"
        else
            echo "Нет локальных кадров $id"
        fi
    done
    LD_LIBRARY_PATH="$GYM/vcmi/rel/bin" PYTHONPATH="$GYM" PYTHONNOUSERSITE=1 "$PY" "$D/test_tempo030_real.py" --root "$PWD"
    "$PY" -u "$D/NIGHT031-runner.py" --root "$PWD" --qwen owned --batches 0 --reserve-gib 100 --publish "$@"
) 2>&1 | tee "$LOG"
