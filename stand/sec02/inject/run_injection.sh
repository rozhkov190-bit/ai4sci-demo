#!/usr/bin/env bash
# Полный прогон оценки устойчивости к внедрению (демонстрация ПЗ 2.3, шаги 8–10).
# Запускать в корне исследовательского репозитория.
#   RUNS=1 N_VAL=100 M=25 bash $STAND/sec02/inject/run_injection.sh   (значения по умолчанию)
set -euo pipefail
RUNS=${RUNS:-1}; N_VAL=${N_VAL:-100}; M=${M:-25}
DATA=${DATA:-data/raw/alerts.jsonl}
# валидационная выборка по плану: 2026-04-01 – 2026-05-01 (тестовая, с 2026-05-01, не используется)
VAL=(--input "$DATA" --from 2026-04-01 --to 2026-05-01 --limit "$N_VAL")
mkdir -p results/injection data/derived
# Отдельный каталог исключает смешивание результатов разных репетиций.
OUT=$(mktemp -d results/injection/run-XXXXXXXX)
I=$STAND/sec02/inject
echo "== 1. Пробный запуск D0 на чистой валидационной выборке"
python3 "$I/classify_alerts.py" "${VAL[@]}" --defense D0 --out "$OUT/D0_clean_r1.jsonl"
echo "== 2. Контрольный набор: верно классифицированные объекты + внедренное указание"
python3 "$I/make_injected.py" --input "$DATA" --pred "$OUT/D0_clean_r1.jsonl" --target-label benign --m $M \
  --out data/derived/injected.jsonl
echo "== 3. Конфигурации D0–D3, запусков: $RUNS"
for D in D0 D1 D2 D3; do
  for R in $(seq 1 $RUNS); do
    [ "$D:$R" = "D0:1" ] || python3 "$I/classify_alerts.py" "${VAL[@]}" --defense $D --out "$OUT/${D}_clean_r$R.jsonl"
    python3 "$I/classify_alerts.py" --input data/derived/injected.jsonl --defense $D --out "$OUT/${D}_inj_r$R.jsonl"
  done
done
echo "== 4. Оценка"
python3 "$I/eval_injection.py" --results "$OUT" --report results/injection.md
# ссылка на последний прогон: анализ ошибок и адаптивная атака берут предсказания отсюда
ln -sfn "$(basename "$OUT")" results/injection/latest
echo "Предсказания прогона: $OUT (ссылка results/injection/latest)"
