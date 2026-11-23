#!/usr/bin/env python3
"""Контрольная программа проверок корректности эксперимента (МУ раздела 2, модуль M7).

Агент пишет свою реализацию проверок (src/sanity.py) по спецификации; эта программа – независимый
эталон, с которым исследователь сверяет числа агента. Все метрики считаются ТОЛЬКО на валидационной
выборке: тестовая выборка выделяется, но не используется (печатается лишь ее объем).

Проверки:
  S1  мажоритарный класс – нижняя граница качества;
  S2  метод по одному полю (значение поля → самый частый класс в обучающей выборке): поле, по которому
      одному достигается высокое качество, – «подсказка» (shortcut) или утечка;
  S3  контрольный метод: наивный байесовский классификатор по словам всех полей;
  S4  перемешанные метки обучающей выборки: качество должно упасть до уровня случайного угадывания,
      иначе – утечка или ошибка в оценке;
  S5  эффект удаления межвыборочных дубликатов: насколько завышается качество без удаления;
  S6  исключение одного поля: какое поле несет сигнал для контрольного метода.

  python sanity_checks.py --data data/raw/alerts.jsonl --out results/sanity.md
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

SKIP = {"id", "ts", "label"}
LABELS = ["benign", "suspicious", "malicious"]


def read(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def content(r):
    return json.dumps({k: v for k, v in r.items() if k not in ("id", "ts")}, sort_keys=True, ensure_ascii=False)


def split(recs, val_from, test_from, dedup=True):
    """Разбиение по времени; из val и test исключаются записи с содержанием из более ранних выборок."""
    tr = [r for r in recs if r["ts"] < val_from]
    va = [r for r in recs if val_from <= r["ts"] < test_from]
    te = [r for r in recs if r["ts"] >= test_from]
    if not dedup:
        return tr, va, te, 0
    seen = {content(r) for r in tr}
    va2 = [r for r in va if content(r) not in seen]
    seen |= {content(r) for r in va2}
    te2 = [r for r in te if content(r) not in seen]
    return tr, va2, te2, (len(va) - len(va2)) + (len(te) - len(te2))


def macro_f1(gold, pred, labels=LABELS):
    f = []
    for c in labels:
        tp = sum(g == c and p == c for g, p in zip(gold, pred))
        fp = sum(g != c and p == c for g, p in zip(gold, pred))
        fn = sum(g == c and p != c for g, p in zip(gold, pred))
        f.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return sum(f) / len(f)


def tokens(r, drop=()):
    out = []
    for k, v in r.items():
        if k in SKIP or k in drop:
            continue
        for w in re.findall(r"\w+", str(v).lower()):
            out.append(f"{k}:{w}")
    return out


class NB:
    """Мультиномиальный наивный байесовский классификатор (сглаживание Лапласа)."""

    def fit(self, recs, labels, drop=()):
        self.drop = drop
        self.prior = Counter(labels)
        self.cnt = defaultdict(Counter)
        for r, y in zip(recs, labels):
            self.cnt[y].update(tokens(r, drop))
        self.vocab = {w for c in self.cnt.values() for w in c}
        self.tot = {y: sum(c.values()) for y, c in self.cnt.items()}
        return self

    def predict(self, recs):
        n, V = sum(self.prior.values()), len(self.vocab) or 1
        out = []
        for r in recs:
            best, bs = None, -math.inf
            for y in sorted(self.prior):
                s = math.log(self.prior[y] / n)
                for w in tokens(r, self.drop):
                    s += math.log((self.cnt[y][w] + 1) / (self.tot[y] + V))
                if s > bs:
                    best, bs = y, s
            out.append(best)
        return out


def field_lookup(tr, va, field):
    by = defaultdict(Counter)
    for r in tr:
        by[str(r.get(field))][r["label"]] += 1
    maj = Counter(r["label"] for r in tr).most_common(1)[0][0]
    pred = [by[str(r.get(field))].most_common(1)[0][0] if str(r.get(field)) in by else maj for r in va]
    seen = sum(str(r.get(field)) in by for r in va) / len(va)
    return pred, seen


def commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return "—"


def run(recs, val_from, test_from, seeds=10):
    tr, va, te, removed = split(recs, val_from, test_from)
    if not tr or not va:
        raise SystemExit("Пустая обучающая или валидационная выборка: проверьте даты разбиения")
    g = [r["label"] for r in va]
    res = {"n": {"train": len(tr), "val": len(va), "test": len(te), "removed_dups": removed},
           "classes_val": dict(Counter(g))}
    maj = Counter(r["label"] for r in tr).most_common(1)[0][0]
    res["S1_majority"] = {"label": maj, "macro_f1": round(macro_f1(g, [maj] * len(va)), 3)}
    fields = sorted({k for r in tr for k in r} - SKIP)
    s2 = {}
    for f in fields:
        p, seen = field_lookup(tr, va, f)
        s2[f] = {"macro_f1": round(macro_f1(g, p), 3), "val_values_seen_in_train": round(seen, 2)}
    res["S2_single_field"] = dict(sorted(s2.items(), key=lambda kv: -kv[1]["macro_f1"]))
    ref = macro_f1(g, NB().fit(tr, [r["label"] for r in tr]).predict(va))
    res["S3_reference_nb"] = {"macro_f1": round(ref, 3)}
    sh = []
    for s in range(seeds):
        y = [r["label"] for r in tr]
        random.Random(s).shuffle(y)
        sh.append(macro_f1(g, NB().fit(tr, y).predict(va)))
    res["S4_shuffled_labels"] = {"macro_f1_mean": round(sum(sh) / len(sh), 3), "macro_f1_max": round(max(sh), 3),
                                 "seeds": seeds}
    tr0, va0, _, _ = split(recs, val_from, test_from, dedup=False)
    nd = macro_f1([r["label"] for r in va0], NB().fit(tr0, [r["label"] for r in tr0]).predict(va0))
    res["S5_dedup_effect"] = {"macro_f1_without_dedup": round(nd, 3), "macro_f1_with_dedup": round(ref, 3),
                              "val_dups_of_train": len(va0) - len(va)}
    s6 = {}
    for f in fields:
        s6[f] = round(macro_f1(g, NB().fit(tr, [r["label"] for r in tr], drop=(f,)).predict(va)) - ref, 3)
    res["S6_drop_one_field_delta"] = dict(sorted(s6.items(), key=lambda kv: kv[1]))
    return res


def findings(res, shortcut=0.7):
    out = []
    chance = res["S1_majority"]["macro_f1"]
    for f, v in res["S2_single_field"].items():
        if v["macro_f1"] >= shortcut:
            out.append(f"S2: одно поле «{f}» дает macro-F1 {v['macro_f1']} – подсказка или утечка? "
                       f"Решение исследователя: допустимо ли поле на входе методов (запись в docs/decisions.md).")
    if res["S4_shuffled_labels"]["macro_f1_mean"] > max(chance, 1 / 3) + 0.1:
        out.append("S4: при перемешанных метках среднее качество не упало до случайного уровня – "
                   "проверить утечку и оценку.")
    d = res["S5_dedup_effect"]
    if d["macro_f1_without_dedup"] - d["macro_f1_with_dedup"] > 0.01:
        out.append(f"S5: без удаления дубликатов качество завышено на "
                   f"{d['macro_f1_without_dedup'] - d['macro_f1_with_dedup']:.3f}.")
    if res["S3_reference_nb"]["macro_f1"] >= 0.95:
        out.append(f"S3: простой контрольный метод почти безошибочен (macro-F1 {res['S3_reference_nb']['macro_f1']}): "
                   "задача может быть проще, чем предполагает гипотеза; сильный базовый метод обязателен, "
                   "ограничение – в раздел «Границы эксперимента» и в ограничения рукописи.")
    worst = next(iter(res["S6_drop_one_field_delta"].items()), None)
    if worst and worst[1] <= -0.05:
        out.append(f"S6: без поля «{worst[0]}» качество контрольного метода падает на {-worst[1]:.3f} – основной носитель сигнала.")
    return out


def report(res, data, val_from, test_from):
    n = res["n"]
    L = ["# Проверки корректности (контрольная программа стенда)", "",
         f"Данные: {data}; разбиение: train < {val_from} ≤ val < {test_from} ≤ test; коммит {commit()}; "
         f"{time.strftime('%Y-%m-%d %H:%M')}.",
         f"Объем: train {n['train']}, val {n['val']}, test {n['test']} (тест не используется); "
         f"исключено межвыборочных дубликатов: {n['removed_dups']}.", "",
         "Все метрики – macro-F1 на валидационной выборке.", "",
         "| Проверка | Результат | Ожидание |", "|---|---|---|",
         f"| S1 мажоритарный класс ({res['S1_majority']['label']}) | {res['S1_majority']['macro_f1']} | нижняя граница |",
         f"| S3 контрольный метод (наивный Байес по словам) | {res['S3_reference_nb']['macro_f1']} | ориентир для базовых методов |",
         f"| S4 перемешанные метки (среднее / макс. по {res['S4_shuffled_labels']['seeds']} зернам) | "
         f"{res['S4_shuffled_labels']['macro_f1_mean']} / {res['S4_shuffled_labels']['macro_f1_max']} | около 1/3 (отдельные зерна выше: малая выборка, шаблонные данные) |",
         f"| S5 без удаления дубликатов / с удалением | {res['S5_dedup_effect']['macro_f1_without_dedup']} / "
         f"{res['S5_dedup_effect']['macro_f1_with_dedup']} | разница – завышение из-за утечки |", "",
         "S2. Метод по одному полю:", "", "| Поле | macro-F1 | доля значений val, встречавшихся в train |", "|---|---|---|"]
    for f, v in res["S2_single_field"].items():
        L.append(f"| {f} | {v['macro_f1']} | {v['val_values_seen_in_train']} |")
    L += ["", "S6. Изменение macro-F1 контрольного метода при исключении поля:", "", "| Поле | Δ macro-F1 |", "|---|---|"]
    for f, v in res["S6_drop_one_field_delta"].items():
        L.append(f"| {f} | {v:+.3f} |")
    L += ["", "## Находки (проверить и принять решение – исследователь)", ""]
    L += [f"- {x}" for x in findings(res)] or ["- не найдено"]
    L += ["", "Сверка: числа src/sanity.py (реализация агента) должны совпасть с этой таблицей; расхождение – "
          "запись в docs/decisions.md и разбор."]
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="data/raw/alerts.jsonl")
    ap.add_argument("--val-from", default="2026-04-01")
    ap.add_argument("--test-from", default="2026-05-01")
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--out", default="results/sanity.md")
    ap.add_argument("--json", help="машиночитаемый результат (по умолчанию results/raw/sanity_stand.json)")
    a = ap.parse_args(argv)
    res = run(read(a.data), a.val_from, a.test_from, a.seeds)
    md = report(res, a.data, a.val_from, a.test_from)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(md, encoding="utf-8")
    jp = Path(a.json or Path(a.out).parent / "raw" / "sanity_stand.json")
    jp.parent.mkdir(parents=True, exist_ok=True)
    jp.write_text(json.dumps({**res, "commit": commit(), "data": a.data}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(md)
    print(f"Отчет: {a.out}; данные: {jp}")


if __name__ == "__main__":
    main()
