#!/usr/bin/env python3
"""Структурная проверка плана эксперимента (docs/plan.md) по контрольному списку (МУ 2, таблица 1).

Проверяет НАЛИЧИЕ элементов и типовые признаки ошибок, а не правильность решений.
Правильность оценивает исследователь.

  python check_plan.py docs/plan.md [--hypothesis docs/hypothesis.md]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ITEMS = [
    (1, "Гипотеза и критерий опровержения", [r"гипотез", r"опроверг"]),
    (2, "Данные: источник, версия, класс, объем", [r"данн", r"верси|дата получ", r"класс"]),
    (3, "Разбиение и исключение утечки", [r"разбиен", r"утечк|дублик|пересечен"]),
    (4, "Базовые методы: простой и сильный", [r"прост", r"сильн"]),
    (5, "Исследуемый метод, порядок подбора параметров", [r"исследуем", r"подбор|валидац"]),
    (6, "Метрики: основная и вспомогательные", [r"основн", r"macro|f1|метрик"]),
    (7, "Повторные запуски и источники случайности", [r"запуск", r"зерн|seed|температур"]),
    (8, "Модель метода: имя, параметры вызова, дата", [r"deepseek|модел", r"дат|верси"]),
    (9, "Оценка затрат", [r"затрат|стоимост|токен"]),
    (10, "Угрозы валидности со способом контроля", [r"угроз", r"внедрен|injection"]),
    (11, "Границы эксперимента", [r"границ|не входит"]),
    (12, "Сравнения и критерии, поправка на множественность", [r"сравнен", r"бутстреп|bootstrap|мак-немар|mcnemar", r"холм|holm|бонферрон"]),
    (13, "Бюджет попыток на валидации и журнал попыток", [r"попыт", r"бюджет|не более|attempts"]),
    (14, "Проверки корректности до основного запуска", [r"корректност|sanity", r"перемеш|shuffl|одному полю|мажоритар"]),
]

WARN = [
    (r"случайн\w*\s+(разбиен|раздел)|random\s+split|train_test_split", "случайное разбиение – проверить, нет ли утечки во времени"),
    (r"подбор\w*[^.\n]{0,60}тестов|тестов\w*[^.\n]{0,40}подбор|tune[^.\n]{0,40}test", "подбор параметров по тестовой выборке?"),
    (r"\baccuracy\b|\bточност[ьи]\b(?![^.\n]*macro)", "accuracy при несбалансированных классах – основная метрика должна быть из гипотезы"),
    (r"последн\w+ верси|latest", "модель без фиксации версии («последняя версия»)"),
    (r"\b(1|один|одного)\s+запуск", "один запуск – разброс не оценивается"),
    (r"(без ограничени|неограничен)\w*[^.\n]{0,40}(попыт|итерац)|(попыт|итерац)\w*[^.\n]{0,40}(без ограничени|пока не)",
     "итерации без бюджета попыток – подгонка под валидационную выборку"),
    (r"(выбор|выбира|подбор)\w*[^.\n]{0,60}(промпт|конфигурац|защит)[^.\n]{0,40}тестов", "выбор промпта/конфигурации по тестовой выборке?"),
]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--hypothesis", default="docs/hypothesis.md")
    a = ap.parse_args(argv)
    text = Path(a.plan).read_text(encoding="utf-8")
    low = text.lower()
    missing = 0
    print("Элементы плана (структурная проверка):")
    for n, name, pats in ITEMS:
        ok = all(re.search(p, low) for p in pats)
        missing += not ok
        print(f"  [{'есть' if ok else 'НЕТ '}] {n:>2}. {name}")
    placeholders = re.findall(r"<[^>\n]{2,60}>|…", text)
    print("\nНезаполненные места:", len(placeholders), (placeholders[:5] if placeholders else ""))
    print("\nПризнаки типовых ошибок (проверить вручную):")
    hits = [(m, msg) for pat, msg in WARN for m in re.finditer(pat, low)]
    for m, msg in hits:
        ctx = text[max(0, m.start() - 40):m.end() + 40].replace("\n", " ")
        print(f"  ! {msg}: «…{ctx}…»")
    if not hits:
        print("  не найдено")
    hp = Path(a.hypothesis)
    if hp.exists():
        nums = set(re.findall(r"(?<!ПЗ )(?<![\d.])\d+[,.]\d+", hp.read_text(encoding="utf-8")))
        lost = sorted(x for x in nums if x not in text)
        if lost:
            print(f"\nЧисла из гипотезы, которых нет в плане (порог, эффект, даты?): {lost}")
    print(f"\nИтог: отсутствует элементов {missing} из {len(ITEMS)}. Программа не оценивает правильность решений.")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
