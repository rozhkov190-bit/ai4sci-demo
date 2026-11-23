#!/usr/bin/env python3
"""Журнал попыток (journal/attempts.jsonl): каждый запуск на валидационной выборке, по результатам
которого выбирается конфигурация метода, промпт, параметры или мера защиты.

Зачем: итерации агента на валидации – это степени свободы исследователя. «Лучшая из N попыток»
завышена тем сильнее, чем больше N; поэтому число попыток фиксируется и входит в отчет, бюджет
попыток задается в плане (раздел «Бюджет попыток»), а тестовая выборка используется один раз –
в финальном запуске выбранных конфигураций (все методы и повторные запуски – одна запись split=test),
после которого попыток на валидации нет.

  python attempts.py log --what "D3, промпт v2: примеры для auth" --config experiments/llm_d3.yaml \
      --split val --metric macro_f1=0.81 --metric parse_fail=0 --kept yes --by agent
  python attempts.py summary [--budget 20]
  python attempts.py check            # код возврата 1: попытки после теста, повторный тест, превышен бюджет
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

DEFAULT = "journal/attempts.jsonl"


def git(*args):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return ""


def read(path=DEFAULT):
    p = Path(path)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def log_attempt(what, *, config=None, split="val", metrics=None, kept=None, by="agent", note="", path=DEFAULT):
    """Добавляет запись о попытке. Возвращает запись (с номером попытки)."""
    if split not in ("val", "test", "trial"):
        raise ValueError("split: val | test | trial")
    cfg_sha = None
    if config and Path(config).is_file():
        cfg_sha = hashlib.sha256(Path(config).read_bytes()).hexdigest()[:12]
    elif config:
        cfg_sha = hashlib.sha256(str(config).encode()).hexdigest()[:12]
    rec = {"n": len(read(path)) + 1, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "what": what, "config": config,
           "config_sha": cfg_sha, "split": split, "metrics": metrics or {}, "kept": kept, "by": by, "note": note,
           "commit": git("rev-parse", "--short", "HEAD") or None, "dirty": bool(git("status", "--porcelain"))}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def _num(v):
    try:
        return float(v)
    except ValueError:
        return v


def problems(recs, budget=None):
    out = []
    test = [r for r in recs if r["split"] == "test"]
    val = [r for r in recs if r["split"] == "val"]
    if test:
        after = [str(r["n"]) for r in val if r["n"] > test[0]["n"]]
        if after:
            out.append(f"попытки на валидации после использования теста (№ {test[0]['n']}): " + ", ".join(after)
                       + " – выбор конфигурации мог учитывать тест")
    if len(test) > 1:
        out.append(f"тестовая выборка использована {len(test)} раза: допустим один финальный запуск "
                   "(все методы и повторные запуски – одна запись)")
    if budget is not None and len(val) > budget:
        out.append(f"превышен бюджет попыток на валидации: {len(val)} > {budget} (изменение бюджета – запись в docs/decisions.md)")
    dirty = [str(r["n"]) for r in recs if r.get("dirty")]
    if dirty:
        out.append("попытки на незафиксированном коде (нельзя воспроизвести по коммиту): " + ", ".join(dirty))
    return out


def summary(recs, metric=None, budget=None):
    L = [f"Попыток всего: {len(recs)} (val: {sum(r['split'] == 'val' for r in recs)}, "
         f"test: {sum(r['split'] == 'test' for r in recs)}, trial: {sum(r['split'] == 'trial' for r in recs)})"]
    if budget is not None:
        L[0] += f"; бюджет на валидации: {budget}"
    L += ["", "| № | Что меняли | split | Метрики | Оставлено | Кто | Коммит |", "|---|---|---|---|---|---|---|"]
    for r in recs:
        m = ", ".join(f"{k}={v}" for k, v in r["metrics"].items())
        L.append(f"| {r['n']} | {r['what']} | {r['split']} | {m} | {r.get('kept') or '—'} | {r.get('by')} | "
                 f"{r.get('commit') or '—'}{'*' if r.get('dirty') else ''} |")
    val = [r for r in recs if r["split"] == "val"]
    metric = metric or next((k for r in val for k in r["metrics"]), None)
    if metric and val:
        scored = [r for r in val if isinstance(_num(str(r["metrics"].get(metric, ""))), float)]
        if scored:
            best = max(scored, key=lambda r: float(r["metrics"][metric]))
            L += ["", f"Лучшая попытка по {metric}: № {best['n']} ({best['metrics'][metric]}) – выбрана из {len(scored)}. "
                  f"В отчет: «конфигурация выбрана на валидационной выборке; попыток: {len(scored)}»."]
    issues = problems(recs, budget)
    L += ["", "Замечания:"] + [f"  ! {x}" for x in issues] if issues else ["", "Замечаний нет."]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--journal", default=DEFAULT)
    sub = ap.add_subparsers(dest="cmd", required=True)
    lg = sub.add_parser("log", help="записать попытку")
    lg.add_argument("--what", required=True, help="что изменено в этой попытке")
    lg.add_argument("--config", help="файл конфигурации (или краткое описание)")
    lg.add_argument("--split", default="val", choices=["val", "test", "trial"])
    lg.add_argument("--metric", action="append", default=[], help="имя=значение (можно несколько)")
    lg.add_argument("--kept", choices=["yes", "no"])
    lg.add_argument("--by", default="agent", choices=["agent", "researcher"])
    lg.add_argument("--note", default="")
    sm = sub.add_parser("summary", help="сводка попыток")
    sm.add_argument("--metric")
    sm.add_argument("--budget", type=int)
    ck = sub.add_parser("check", help="проверка: тест не использован, бюджет не превышен")
    ck.add_argument("--budget", type=int)
    a = ap.parse_args(argv)
    if a.cmd == "log":
        metrics = {}
        for m in a.metric:
            if "=" not in m:
                ap.error(f"--metric {m!r}: нужен формат имя=значение")
            k, v = m.split("=", 1)
            metrics[k.strip()] = _num(v.strip())
        r = log_attempt(a.what, config=a.config, split=a.split, metrics=metrics, kept=a.kept, by=a.by,
                        note=a.note, path=a.journal)
        print(f"Попытка № {r['n']} записана в {a.journal} (коммит {r['commit'] or '—'}{', есть незафиксированные изменения' if r['dirty'] else ''})")
        if a.split == "test":
            print("ВНИМАНИЕ: запись о тестовой выборке. Допустим один финальный запуск; после него попыток на валидации нет.")
    elif a.cmd == "summary":
        print(summary(read(a.journal), a.metric, a.budget))
    else:
        issues = problems(read(a.journal), a.budget)
        for x in issues:
            print("!", x)
        print("Замечаний нет." if not issues else "")
        return 1 if issues else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
