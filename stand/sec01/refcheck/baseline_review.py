#!/usr/bin/env python3
"""Базовый уровень: список литературы от модели БЕЗ инструментов (по памяти модели).

Один вызов модели профиля external без серверов MCP и без поиска. Ответ – BibTeX.
Результат затем проверяется check_refs.py и сравнивается с обзором агента с MCP.

  python baseline_review.py --topic "LLM для сортировки оповещений SOC" --n 15 --out refs/baseline.bib
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import llm  # noqa: E402

PROMPT = """Приведи {n} ключевых научных работ по теме «{topic}» (2018–2026 гг.),
включая не менее трех обзорных. Для каждой работы укажи DOI или идентификатор arXiv.
Ответ – только записи BibTeX (поля author, title, year, journal или booktitle, doi или eprint),
без пояснений и без разметки Markdown."""


def extract_bib(text: str) -> str:
    text = re.sub(r"^```\w*\s*|```\s*$", "", text.strip(), flags=re.M)
    start = text.find("@")
    return text[start:].strip() + "\n" if start >= 0 else ""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--out", default="refs/baseline.bib")
    ap.add_argument("--profile", default="external")
    ap.add_argument("--model", default=None)
    a = ap.parse_args(argv)
    r = llm.chat([{"role": "user", "content": PROMPT.format(n=a.n, topic=a.topic)}],
                 profile=a.profile, model=a.model, temperature=0.0, max_tokens=4000,
                 purpose="baseline_review")
    bib = extract_bib(r["text"])
    if not bib:
        sys.exit("модель не вернула записей BibTeX; ответ:\n" + r["text"][:1000])
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    header = (f"% Базовый список: модель {r['model']} без инструментов, тема «{a.topic}».\n"
              f"% Получен baseline_review.py; ссылки НЕ проверены – см. check_refs.py.\n\n")
    out.write_text(header + bib, encoding="utf-8")
    print(f"Записей: {bib.count('@')}; модель: {r['model']}; токены: {r['usage']}; файл: {out}")


if __name__ == "__main__":
    main()
