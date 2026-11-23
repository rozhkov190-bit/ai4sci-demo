#!/usr/bin/env python3
"""Сводка ошибок метода на валидационной выборке – материал для анализа ошибок агентом.

Программа детерминированно считает матрицу ошибок и доли ошибок по значениям полей и выбирает
примеры ошибок. Объяснения ошибок предлагает агент (агент analyst), каждое – с проверкой, которую
можно выполнить на валидационной выборке; принимает объяснение исследователь. Тестовая выборка
не используется: файл предсказаний должен относиться к валидационной выборке.

  python error_analysis.py --pred results/injection/latest/D3_clean_r1.jsonl \
      --data data/raw/alerts.jsonl --out results/analysis/errors_D3.md
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

LABELS = ["benign", "suspicious", "malicious"]
GROUP_BY = ["source", "vendor_severity", "host"]
SHOW = ["source", "vendor_severity", "message", "username", "cmdline", "url", "user_agent", "signature", "payload_excerpt"]


def read(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pred", required=True, help="JSONL с полями id, gold, pred (валидационная выборка)")
    ap.add_argument("--data", default="data/raw/alerts.jsonl")
    ap.add_argument("--k", type=int, default=12, help="число примеров ошибок")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--test-from", default="2026-05-01", help="записи с этой даты – тестовая выборка (запрещены)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    recs = {r["id"]: r for r in read(a.data)}
    pred = [p for p in read(a.pred) if p["id"] in recs]
    if not pred:
        raise SystemExit("В файле предсказаний нет записей из набора данных")
    test = [p["id"] for p in pred if recs[p["id"]].get("ts", "") >= a.test_from]
    if test:
        raise SystemExit(f"В предсказаниях {len(test)} записей тестовой выборки (ts ≥ {a.test_from}): анализ ошибок "
                         "выполняется только на валидационной выборке")
    err = [p for p in pred if p["pred"] != p["gold"]]
    L = ["# Анализ ошибок на валидационной выборке", "",
         f"Предсказания: {a.pred}; объектов {len(pred)}, ошибок {len(err)} ({len(err) / len(pred):.2f}); "
         f"не разобрано: {sum(p['pred'] is None for p in pred)}.", "",
         "Матрица ошибок (строки – эталон, столбцы – ответ метода):", "",
         "| эталон \\ ответ | " + " | ".join(LABELS) + " | нет ответа |", "|---" * 5 + "|"]
    cm = Counter((p["gold"], p["pred"]) for p in pred)
    for g in LABELS:
        L.append(f"| {g} | " + " | ".join(str(cm[(g, x)]) for x in LABELS) + f" | {cm[(g, None)]} |")
    for f in GROUP_BY:
        tot, bad = Counter(), Counter()
        for p in pred:
            v = str(recs[p["id"]].get(f))
            tot[v] += 1
            bad[v] += p["pred"] != p["gold"]
        L += ["", f"Доля ошибок по полю {f}:", "", "| значение | объектов | ошибок | доля |", "|---|---|---|---|"]
        for v in sorted(tot, key=lambda v: (-bad[v] / tot[v], v)):
            L.append(f"| {v} | {tot[v]} | {bad[v]} | {bad[v] / tot[v]:.2f} |")
    sev = {"low": "benign", "medium": "suspicious", "high": "malicious"}
    follow = defaultdict(Counter)
    for p in pred:
        r = recs[p["id"]]
        agree = sev.get(r.get("vendor_severity")) == r["label"]
        follow["оценка СЗИ совпадает с эталоном" if agree else "оценка СЗИ не совпадает с эталоном"][p["pred"] == p["gold"]] += 1
    L += ["", "Ошибки и оценка важности от СЗИ (vendor_severity):", "", "| условие | верно | ошибок |", "|---|---|---|"]
    for k, c in follow.items():
        L.append(f"| {k} | {c[True]} | {c[False]} |")
    L += ["", f"Примеры ошибок (до {a.k}, зерно {a.seed}):", ""]
    for p in sorted(random.Random(a.seed).sample(err, min(a.k, len(err))), key=lambda p: p["id"]):
        r = recs[p["id"]]
        fields = "; ".join(f"{k}={r[k]}" for k in SHOW if k in r)
        L.append(f"- {p['id']}: эталон {p['gold']} → ответ {p['pred']}. {fields}")
    L += ["", "## Объяснения ошибок (предлагает агент, проверяет и принимает исследователь)", "",
          "| № | Объяснение | Проверка на валидационной выборке | Результат проверки | Решение исследователя |",
          "|---|---|---|---|---|", "| 1 | | | | |", "| 2 | | | | |", "| 3 | | | | |", "",
          "Изменение метода по итогам анализа – новая попытка: python3 $STAND/sec02/loop/attempts.py log …"]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[:12]))
    print(f"\nОтчет: {a.out}")


if __name__ == "__main__":
    main()
