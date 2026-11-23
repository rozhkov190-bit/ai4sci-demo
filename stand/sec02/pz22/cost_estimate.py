#!/usr/bin/env python3
"""Оценка затрат на исследуемый метод по пробному запуску (журнал вызовов common/llm.py).

Затраты ≈ N × R × K × (T_вх × Ц_вх + T_вых × Ц_вых), T – средние по пробному запуску.
Цены – за 1 млн токенов, USD; сверить с тарифом провайдера на дату расчета
(https://api-docs.deepseek.com/quick_start/pricing). Скидка на кэшированный вход не учитывается
(оценка сверху).

  python cost_estimate.py --trial journal/llm_calls.jsonl --purpose classify_D0 --n 2000 --runs 5 --configs 3 \
      --price-in 0.14 --price-out 0.28
"""
from __future__ import annotations

import argparse
import json
import statistics as st
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trial", required=True)
    ap.add_argument("--purpose", help="учитывать только вызовы с этим назначением (например classify_D0)")
    ap.add_argument("--n", type=int, required=True)
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--configs", type=int, default=1)
    ap.add_argument("--price-in", type=float, required=True, help="USD за 1 млн входных токенов")
    ap.add_argument("--price-out", type=float, required=True, help="USD за 1 млн выходных токенов")
    ap.add_argument("--limit-usd", type=float)
    a = ap.parse_args()
    recs = [json.loads(l) for l in Path(a.trial).read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.purpose:
        recs = [r for r in recs if r.get("purpose") == a.purpose]
    recs = [r for r in recs if r.get("prompt_tokens") is not None]
    if not recs:
        raise SystemExit("в журнале нет вызовов с данными о токенах")
    t_in = st.mean(r["prompt_tokens"] for r in recs)
    t_out = st.mean(r["completion_tokens"] or 0 for r in recs)
    calls = a.n * a.runs * a.configs
    cost = calls * (t_in * a.price_in + t_out * a.price_out) / 1e6
    print(f"Пробный запуск: {len(recs)} вызовов; T_вх = {t_in:.0f}, T_вых = {t_out:.0f} токенов "
          f"(модели: {sorted({r.get('model') for r in recs})}; режим рассуждения: {sorted({str(r.get('thinking')) for r in recs})})")
    print(f"Вызовов: {a.n} × {a.runs} × {a.configs} = {calls}")
    print(f"Оценка затрат: {cost:.2f} USD (без скидки на кэшированный вход)")
    print(f"Время при среднем {st.mean(r['latency_s'] for r in recs):.1f} с на вызов и 8 потоках: "
          f"≈ {calls * st.mean(r['latency_s'] for r in recs) / 8 / 60:.0f} мин")
    if a.limit_usd is not None:
        print("Лимит ключа:", a.limit_usd, "USD –", "в пределах" if cost <= a.limit_usd else "ПРЕВЫШЕН: скорректировать план")


if __name__ == "__main__":
    main()
