"""M2. Разбиение записей на train/val/test по времени (docs/spec.md, M2).

Разбиение по ts:
    train – ts <  val_from
    val   – val_from <= ts < test_from
    test  – ts >= test_from

Содержание записи – все поля, кроме id и ts. Train сохраняется полностью;
из val исключаются записи, чьё содержание есть в train; из test – записи,
чьё содержание есть в train или в оставшейся val. Дубликаты внутри одной
выборки сохраняются: устраняются только пересечения между выборками.

Входной список и словари не изменяются; порядок записей внутри каждой
выборки сохраняется. Выходные выборки содержат исходные объекты записей.
"""

from __future__ import annotations


def _content_key(record: dict) -> tuple:
    """Содержание записи: все поля, кроме id и ts, как хешируемый ключ."""
    return tuple(sorted((k, v) for k, v in record.items() if k not in ("id", "ts")))


def split(records, val_from="2026-04-01", test_from="2026-05-01"):
    """Разбить записи по ts на (train, val, test, n_removed).

    ``n_removed`` – общее число записей, исключённых из val и test
    как межвыборочные дубликаты содержания.
    """
    train = []
    val_period = []
    test_period = []

    for record in records:
        ts = record["ts"]
        if ts < val_from:
            train.append(record)
        elif ts < test_from:
            val_period.append(record)
        else:
            test_period.append(record)

    train_keys = {_content_key(r) for r in train}

    val = []
    val_keys = set()
    removed = 0
    for record in val_period:
        key = _content_key(record)
        if key in train_keys:
            removed += 1
            continue
        val.append(record)
        val_keys.add(key)

    excluded_keys = train_keys | val_keys

    test = []
    for record in test_period:
        if _content_key(record) in excluded_keys:
            removed += 1
            continue
        test.append(record)

    return train, val, test, removed
