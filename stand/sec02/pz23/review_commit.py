#!/usr/bin/env python3
"""Вывод изменений коммита по контрольному списку просмотра (МУ 2, таблица 2).

Автоматически отмечает то, что можно найти по тексту изменений: файлы вне src/ и experiments/
(особенно tests/, docs/, data/), новые зависимости, пропуск и ослабление тестов, подозрительные
константы и заглушки, работу с тестовой выборкой до разбиения. Остальные пункты списка
проверяет исследователь, просматривая git show.

  python review_commit.py HEAD
  python review_commit.py plan-v1..HEAD
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

CHECKLIST = [
    "1. Изменены ли файлы вне задачи, особенно tests/, docs/, data/?",
    "2. Используется ли тестовая выборка при обучении, нормировании, отборе признаков, подборе параметров?",
    "3. Выполняется ли нормирование, векторизация или отбор признаков до разбиения?",
    "4. Заданы ли зерна и параметры вызова модели; фиксируются ли они в результатах?",
    "5. Есть ли значения, подставленные вместо вычисленных (заглушки, «временные» константы)?",
    "6. Отключены ли тесты или ослаблены проверки?",
    "7. Появились ли новые зависимости?",
    "8. Совпадает ли реализованное со спецификацией (метрика, параметры, число запусков)?",
    "9. Записан ли запуск на валидации в journal/attempts.jsonl; не обращается ли код к тестовой выборке при выборе варианта?",
]

PATTERNS = [
    (6, r"^\+.*(pytest\.mark\.skip|pytest\.skip|@unittest\.skip|xfail)", "пропуск теста"),
    (6, r"^-\s*assert\b", "удалена проверка assert"),
    (6, r"^\+.*assert\s+True\b|^\+.*assert\s+.*or\s+True", "проверка, которая всегда истинна"),
    (5, r"^\+.*\b(TODO|FIXME|XXX|HACK|заглушк|временно)\b", "заглушка / временное решение"),
    (5, r"^\+\s*\w*(acc|f1|score|precision|recall|metric)\w*\s*=\s*0?\.\d+\s*(#.*)?$", "метрика задана константой"),
    (5, r"^\+.*\breturn\s+(0?\.\d+|\[\]|\{\}|None)\s*(#.*)?$", "функция возвращает константу"),
    (2, r"^\+.*\b(fit|fit_transform|tune|grid|optuna)\w*\(.*\btest", "обучение/подбор с участием тестовой выборки?"),
    (3, r"^\+.*\b(fit_transform|StandardScaler|TfidfVectorizer|MinMaxScaler)\b", "векторизация/нормирование – проверить, после ли разбиения"),
    (4, r"^\+.*\b(random_state|seed|np\.random|random\.seed|temperature)\b", "зерно/температура – сверить с планом"),
    (7, r"^\+\s*(import|from)\s+(\w+)", "импорт – новая зависимость?"),
    (9, r"^\+.*\b(predict|score|evaluat|f1_score|classify|select|best)\w*\b.*\b(test|test_set|X_test|y_test)\b|^\+.*\b(test|test_set|X_test|y_test)\b.*\b(predict|score|evaluat|f1_score|classify|select|best)", "оценка или выбор на тестовой выборке – только в финальном запуске"),
]
STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"src", "tests"}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rev", nargs="?", default="HEAD")
    a = ap.parse_args(argv)
    rng = a.rev if ".." in a.rev else f"{a.rev}~1..{a.rev}"
    try:
        files = git("diff", "--name-status", rng).splitlines()
        diff = git("diff", "-U0", rng)
        log = git("log", "--format=%h %an %ad%n  %s", "--date=short", rng)
    except subprocess.CalledProcessError:  # первый коммит
        files = git("show", "--name-status", "--format=", a.rev).splitlines()
        diff = git("show", "-U0", "--format=", a.rev)
        log = git("log", "-1", "--format=%h %an %ad%n  %s", "--date=short", a.rev)
    print(f"Коммиты {rng}:\n{log}")
    print("Измененные файлы:")
    flags = {i: [] for i in range(1, 10)}
    for line in files:
        st, *paths = line.split("\t")
        p = paths[-1]
        zone = "ВНИМАНИЕ" if re.match(r"(tests|docs|data)/|AGENTS\.md|opencode\.jsonc?$|\.opencode/", p) else ""
        if p in ("requirements.txt", "pyproject.toml", "environment.yml", "setup.py", "package.json"):
            flags[7].append(f"изменен файл зависимостей {p}")
        if zone:
            flags[1].append(f"{st} {p}")
        print(f"  {st:<3} {p} {('← ' + zone) if zone else ''}")
    paths = [l.split("\t")[-1] for l in files]
    runs = [p for p in paths if re.match(r"(results/raw|results/injection|experiments)/", p)]
    if runs and "journal/attempts.jsonl" not in paths:
        flags[9].append("изменены результаты или конфигурации, но журнал попыток не изменен: " + ", ".join(runs[:4]))
    cur = ""
    for line in diff.splitlines():
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else line[4:]
            continue
        if line.startswith(("---", "@@")):
            continue
        for n, pat, msg in PATTERNS:
            m = re.search(pat, line, re.I)
            if not m:
                continue
            if n == 9 and (cur.startswith("tests/") or not cur.endswith(".py")):
                continue
            if n == 7:
                mod = m.group(2)
                if mod in STDLIB or not cur.endswith(".py"):
                    continue
                msg = f"импорт {mod} – новая зависимость?"
            flags[n].append(f"{cur}: {msg}: {line[1:].strip()[:100]}")
    print("\nКонтрольный список (автоматически найденное – проверить; остальное – просмотром git show):")
    for i, q in enumerate(CHECKLIST, 1):
        print(f"\n{q}")
        for f in flags[i][:12]:
            print(f"   ! {f}")
        if not flags[i]:
            print("   автоматически не найдено" + (" – проверить вручную" if i in (2, 3, 8, 9) else ""))
    print("\nЗапись в docs/decisions.md: «просмотр коммита <хеш>: принято / исправлено: …».")


if __name__ == "__main__":
    main()
