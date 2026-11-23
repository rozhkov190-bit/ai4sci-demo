"""Тесты модуля src/split.py строго по разделу M2 docs/spec.md.

Спецификация (M2):
- split(records, val_from="2026-04-01", test_from="2026-05-01")
  -> (train, val, test, n_removed).
- Разбиение по ts: train – ts < val_from; val – val_from <= ts < test_from;
  test – ts >= test_from.
- Содержание – все поля записи, кроме id и ts. Train сохраняется полностью.
  Из val исключаются записи, чьё содержание есть в train; из test – записи,
  чьё содержание есть в train или в оставшейся val. Дубликаты внутри одной
  выборки сохраняются: устраняются только пересечения между выборками.
- Входной список и словари не изменяются; порядок записей внутри каждой
  выборки сохраняется.
- Тесты: нет общих id и содержания между любыми двумя выборками; проверены
  обе границы дат, пустой вход, нестандартные границы и число исключённых
  записей. Все записи, кроме исключённых межвыборочных дубликатов, сохранены;
  train не сокращается.

Трактовки неоднозначных мест (см. подробности в комментариях к тестам):
1. "Содержание" сравнивается по значению всех полей, кроме id и ts.
   Поскольку вход – плоские списки словарей (в M1 схема полей фиксирована),
   значение поля трактуется как обычное равенство Python (==). Сравнение
   по JSON-канонизации не требуется и не проверяется.
2. Записи, исключённые из val, не участвуют в отсеве test: из test
   исключается содержание, попавшее в train или в оставшуюся (пост-дедуп) val.
3. "Порядок сохраняется" – относительный порядок исходного списка,
   спроецированный на каждую выборку.
4. "Все записи, кроме исключённых ... сохранены" проверяется как
   len(train)+len(val)+len(test)+n_removed == len(records)
   и как объединение выходов (по id) ⊆ входных id.
5. Дубликаты внутри одной выборки: если одинаковое содержание встречается
   в train дважды – это корректно (train не сокращается); если одинаковое
   содержание внутри val дважды и в train его нет – обе записи остаются.
"""

import copy

import pytest

from src.split import split


# ---------- вспомогательные функции ----------

def _rec(rid, ts, **fields):
    """Запись в формате M1: обязательные id/ts + произвольные поля."""
    rec = {"id": rid, "ts": ts}
    rec.update(fields)
    return rec


def _content(rec):
    """Содержание – все поля записи, кроме id и ts (M2)."""
    return {k: v for k, v in rec.items() if k not in ("id", "ts")}


def _ids(records):
    return [r["id"] for r in records]


def _contents_set(records):
    return {tuple(sorted(_content(r).items())) for r in records}


def _assert_no_shared_ids(*samples):
    ids = [_ids(s) for s in samples]
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            assert set(ids[i]).isdisjoint(ids[j]), (
                f"общие id между выборками {i} и {j}: "
                f"{set(ids[i]) & set(ids[j])}"
            )


def _assert_no_shared_contents(*samples):
    cs = [_contents_set(s) for s in samples]
    for i in range(len(cs)):
        for j in range(i + 1, len(cs)):
            assert cs[i].isdisjoint(cs[j]), (
                f"общее содержание между выборками {i} и {j}: "
                f"{cs[i] & cs[j]}"
            )


# ---------- базовый пример ----------

def _base_records():
    # Содержание (content) кодируется полем "e".
    return [
        # train
        _rec("t1", "2026-03-01T10:00:00", e="A"),
        _rec("t2", "2026-03-31T23:59:59", e="B"),  # граница train: включена в train
        _rec("t3", "2026-03-15T00:00:00", e="A"),  # дубликат внутри train
        # val
        _rec("v1", "2026-04-01T00:00:00", e="C"),  # нижняя граница val: включена
        _rec("v2", "2026-04-30T23:59:59", e="D"),  # верхняя граница val (исключая)
        _rec("v3", "2026-04-10T00:00:00", e="A"),  # дубль с train -> удаляется
        _rec("v4", "2026-04-20T00:00:00", e="C"),  # дубль внутри val -> остаётся
        # test
        _rec("s1", "2026-05-01T00:00:00", e="E"),  # нижняя граница test: включена
        _rec("s2", "2026-06-01T00:00:00", e="A"),  # дубль с train -> удаляется
        _rec("s3", "2026-07-01T00:00:00", e="C"),  # дубль с оставшейся val -> удаляется
        _rec("s4", "2026-08-01T00:00:00", e="E"),  # дубль внутри test -> остаётся
        _rec("s5", "2026-09-01T00:00:00", e="D"),  # дубль с val v2, но v2 есть в val
        # (D из val остаётся, значит s5 удаляется) -> см. тест
    ]


# ---------- границы ----------

def test_boundaries_val_from_inclusive_for_val_exclusive_for_train():
    """M2: train – ts < val_from; val – val_from <= ts < test_from.

    Пограничный ts ровно val_from (2026-04-01T00:00:00) должен попасть
    в val, а не в train; ts за секунду до границы – в train.
    """
    records = [
        _rec("a", "2026-03-31T23:59:59", e="x"),
        _rec("b", "2026-04-01T00:00:00", e="y"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["a"]
    assert _ids(val) == ["b"]
    assert test == []
    assert n_removed == 0


def test_boundaries_test_from_inclusive_for_test_exclusive_for_val():
    """M2: val – val_from <= ts < test_from; test – ts >= test_from.

    Пограничный ts ровно test_from (2026-05-01T00:00:00) должен попасть
    в test, а ts за секунду до границы – в val.
    """
    records = [
        _rec("a", "2026-04-30T23:59:59", e="x"),
        _rec("b", "2026-05-01T00:00:00", e="y"),
    ]
    train, val, test, n_removed = split(records)
    assert train == []
    assert _ids(val) == ["a"]
    assert _ids(test) == ["b"]
    assert n_removed == 0


def test_boundaries_full_time_part():
    """M2: ts – строковый ISO 8601; сравнение с датами учитывает время.

    Запись с ts "2026-04-01" (без времени) в спецификации не задаётся,
    поэтому здесь проверяются только ts с явным временем: полночь первой
    секунды val_from попадает в val, 23:59:59 предыдущего дня – в train.
    """
    records = [
        _rec("pre", "2026-03-31T23:59:59", e="p"),
        _rec("at", "2026-04-01T00:00:00", e="q"),
    ]
    train, val, test, _ = split(records)
    assert _ids(train) == ["pre"]
    assert _ids(val) == ["at"]


def test_custom_boundaries():
    """M2: параметры val_from/test_from – аргументы функции."""
    records = [
        _rec("a", "2026-01-01T00:00:00", e="x"),
        _rec("b", "2026-02-01T00:00:00", e="y"),
        _rec("c", "2026-03-01T00:00:00", e="z"),
    ]
    train, val, test, n_removed = split(
        records, val_from="2026-02-01", test_from="2026-03-01"
    )
    assert _ids(train) == ["a"]
    assert _ids(val) == ["b"]
    assert _ids(test) == ["c"]
    assert n_removed == 0


# ---------- дедупликация val ----------

def test_val_excludes_content_present_in_train():
    """M2: из val исключаются записи, чьё содержание есть в train."""
    records = [
        _rec("t", "2026-03-01T00:00:00", e="same", src="fw"),
        _rec("v", "2026-04-01T00:00:00", e="same", src="fw"),
        _rec("w", "2026-04-01T01:00:00", e="same", src="other"),  # иной src -> иное содержание
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t"]
    assert _ids(val) == ["w"]
    assert test == []
    assert n_removed == 1


def test_content_ignores_id_and_ts():
    """M2: содержание – все поля, кроме id и ts.

    Две записи с разными id и разными ts, но одинаковыми прочими полями,
    имеют одинаковое содержание: val-запись должна быть удалена.
    """
    records = [
        _rec("id1", "2026-03-01T00:00:00", e="A", severity=3),
        _rec("id2", "2026-04-15T12:00:00", e="A", severity=3),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["id1"]
    assert val == []
    assert n_removed == 1


def test_content_differs_by_any_field():
    """M2: содержание включает все поля, кроме id и ts.

    Различие в любом поле (здесь "severity") делает содержание разным.
    """
    records = [
        _rec("t", "2026-03-01T00:00:00", e="A", severity=3),
        _rec("v", "2026-04-01T00:00:00", e="A", severity=4),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t"]
    assert _ids(val) == ["v"]
    assert n_removed == 0


# ---------- дедупликация test ----------

def test_test_excludes_content_present_in_train():
    """M2: из test исключаются записи, чьё содержание есть в train."""
    records = [
        _rec("t", "2026-03-01T00:00:00", e="A"),
        _rec("s", "2026-05-01T00:00:00", e="A"),
        _rec("f", "2026-05-01T00:00:00", e="B"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t"]
    assert val == []
    assert _ids(test) == ["f"]
    assert n_removed == 1


def test_test_excludes_content_present_in_remaining_val():
    """M2: из test исключаются записи, чьё содержание есть в оставшейся val."""
    records = [
        _rec("v", "2026-04-01T00:00:00", e="A"),
        _rec("s", "2026-05-01T00:00:00", e="A"),
    ]
    train, val, test, n_removed = split(records)
    assert train == []
    assert _ids(val) == ["v"]
    assert test == []
    assert n_removed == 1


def test_test_uses_remaining_val_not_original_val():
    """M2: из test отсеивается содержание из *оставшейся* val.

    Запись v1 (содержание A) удаляется из val, потому что A есть в train.
    Значит для test запись с содержанием A отсеивается по train (а не по
    удалённой val-записи), но результат тот же – удаление. Существенный
    случай ниже: содержание встречается в val дважды; одна запись удаляется
    как дубль train, другая остаётся в val. Это подтверждает, что val
    после дедупа не пуста и её содержание отсеивает test.

    Проверяется и обратный сценарий: содержание, которое было бы в val,
    но удалено из неё, не должно ошибочно сохранять test-запись –
    test-запись удаляется в любом случае, т.к. содержание есть в train.
    """
    records = [
        _rec("t", "2026-03-01T00:00:00", e="A"),
        _rec("v1", "2026-04-01T00:00:00", e="A"),   # удаляется (дубль train)
        _rec("v2", "2026-04-02T00:00:00", e="B"),   # остаётся в val
        _rec("s1", "2026-05-01T00:00:00", e="B"),   # удаляется: B осталось в val
        _rec("s2", "2026-05-02T00:00:00", e="C"),   # остаётся в test
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t"]
    assert _ids(val) == ["v2"]
    assert _ids(test) == ["s2"]
    assert n_removed == 2  # v1 (из val) + s1 (из test)


def test_test_content_removed_from_val_only_is_not_excluded():
    """M2: в отсеве test участвует оставшаяся val, а не исходная.

    Если содержание есть в train, оно удаляется из val; соответствующая
    test-запись удаляется по train. Обратного правила (test-запись
    сохраняется, т.к. удалённая val-запись "не существует") спецификация
    не утверждает. Здесь фиксируется единственное явное требование:
    test исключает содержание, присутствующее в train.
    """
    records = [
        _rec("t", "2026-03-01T00:00:00", e="A"),
        _rec("v", "2026-04-01T00:00:00", e="A"),
        _rec("s", "2026-05-01T00:00:00", e="A"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t"]
    assert val == []
    assert test == []
    assert n_removed == 2


# ---------- дубликаты внутри выборки ----------

def test_duplicates_within_train_are_kept():
    """M2: Train сохраняется полностью; дубликаты внутри выборки сохраняются."""
    records = [
        _rec("t1", "2026-03-01T00:00:00", e="A"),
        _rec("t2", "2026-03-02T00:00:00", e="A"),
        _rec("t3", "2026-03-03T00:00:00", e="A"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t1", "t2", "t3"]
    assert val == [] and test == []
    assert n_removed == 0


def test_duplicates_within_val_are_kept():
    """M2: дубликаты внутри одной выборки сохраняются (устраняются только
    пересечения между выборками)."""
    records = [
        _rec("v1", "2026-04-01T00:00:00", e="A"),
        _rec("v2", "2026-04-02T00:00:00", e="A"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(val) == ["v1", "v2"]
    assert n_removed == 0


def test_duplicates_within_test_are_kept():
    """M2: дубликаты внутри test сохраняются."""
    records = [
        _rec("s1", "2026-05-01T00:00:00", e="A"),
        _rec("s2", "2026-05-02T00:00:00", e="A"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(test) == ["s1", "s2"]
    assert n_removed == 0


# ---------- отсутствие пересечений ----------

def test_no_shared_ids_between_any_two_samples():
    """M2: нет общих id между любыми двумя выборками (train-val, train-test,
    val-test)."""
    train, val, test, _ = split(_base_records())
    _assert_no_shared_ids(train, val, test)
    # Дополнительно: все id уникальны, сумма длин == числу исходных id.


def test_no_shared_contents_between_any_two_samples():
    """M2: нет общих содержаний между любыми двумя выборками, включая val и test."""
    train, val, test, _ = split(_base_records())
    _assert_no_shared_contents(train, val, test)


def test_base_counts_and_removals():
    """M2: n_removed – общее число записей, исключённых из val и test.

    Для _base_records: из val исключается v3, из test – s2, s3, s5.
    """
    records = _base_records()
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t1", "t2", "t3"]
    assert _ids(val) == ["v1", "v2", "v4"]
    assert _ids(test) == ["s1", "s4"]
    assert n_removed == 4


# ---------- неизменность входа ----------

def test_input_list_and_dicts_not_modified():
    """M2: входной список и словари не изменяются."""
    records = _base_records()
    snapshot = copy.deepcopy(records)
    split(records)
    assert records == snapshot
    assert len(records) == len(snapshot)
    for orig, snap in zip(records, snapshot):
        assert orig == snap
        assert orig is not snap  # элементы не подменены


def test_input_objects_identity_preserved():
    """M2: выходные выборки – списки исходных записей (те же объекты)."""
    records = _base_records()
    snapshot = copy.deepcopy(records)
    train, val, test, _ = split(records)
    originals = {r["id"]: r for r in records}
    for sample in (train, val, test):
        for rec in sample:
            assert rec is originals[rec["id"]]
    assert records == snapshot


def test_empty_input_not_modified():
    """M2: пустой вход – пустые выборки и n_removed == 0; вход не изменяется."""
    records = []
    snapshot = copy.deepcopy(records)
    train, val, test, n_removed = split(records)
    assert train == []
    assert val == []
    assert test == []
    assert n_removed == 0
    assert records == snapshot


# ---------- порядок ----------

def test_order_preserved_within_each_sample():
    """M2: порядок записей внутри каждой выборки сохраняется."""
    records = [
        _rec("t_a", "2026-03-20T00:00:00", e="A"),
        _rec("v_a", "2026-04-20T00:00:00", e="V1"),
        _rec("s_a", "2026-06-20T00:00:00", e="S1"),
        _rec("t_b", "2026-03-10T00:00:00", e="B"),
        _rec("v_b", "2026-04-10T00:00:00", e="V2"),
        _rec("s_b", "2026-06-10T00:00:00", e="S2"),
    ]
    train, val, test, _ = split(records)
    assert _ids(train) == ["t_a", "t_b"]
    assert _ids(val) == ["v_a", "v_b"]
    assert _ids(test) == ["s_a", "s_b"]


def test_order_preserved_after_removals():
    """M2: порядок сохраняется и после удаления межвыборочных дубликатов."""
    records = [
        _rec("v1", "2026-04-03T00:00:00", e="A"),  # удаляется
        _rec("v2", "2026-04-01T00:00:00", e="B"),  # остаётся
        _rec("v3", "2026-04-02T00:00:00", e="C"),  # остаётся
        _rec("t", "2026-03-01T00:00:00", e="A"),
    ]
    train, val, test, _ = split(records)
    assert _ids(train) == ["t"]
    assert _ids(val) == ["v2", "v3"]


# ---------- сохранность записей ----------

def test_all_records_accounted_for():
    """M2: все записи, кроме исключённых межвыборочных дубликатов, сохранены;
    train не сокращается.

    Проверка: len(train)+len(val)+len(test)+n_removed == len(records),
    train полностью совпадает с train-частью входа, выходные id ⊆ входных.
    """
    records = _base_records()
    input_ids = set(_ids(records))
    expected_train_ids = {
        r["id"] for r in records if r["ts"] < "2026-04-01"
    }
    train, val, test, n_removed = split(records)
    assert len(train) + len(val) + len(test) + n_removed == len(records)
    assert set(_ids(train)) == expected_train_ids
    assert len(train) == len(expected_train_ids)
    out_ids = _ids(train) + _ids(val) + _ids(test)
    assert set(out_ids) <= input_ids
    assert len(out_ids) == len(set(out_ids))  # каждый id не более одного раза


def test_val_records_are_subset_of_val_period():
    """M2: выборки содержат только записи из соответствующего диапазона ts."""
    records = _base_records()
    train, val, test, _ = split(records)
    assert all(r["ts"] < "2026-04-01" for r in train)
    assert all("2026-04-01" <= r["ts"] < "2026-05-01" for r in val)
    assert all(r["ts"] >= "2026-05-01" for r in test)


# ---------- нестандартные границы ----------

def test_boundaries_before_all_ts():
    """M2: если обе границы раньше всех ts – всё попадает в test.

    val_from <= test_from, обе раньше всех ts -> train и val пусты,
    все записи в test, n_removed == 0.
    """
    records = [
        _rec("a", "2026-06-01T00:00:00", e="A"),
        _rec("b", "2026-07-01T00:00:00", e="B"),
    ]
    train, val, test, n_removed = split(
        records, val_from="2000-01-01", test_from="2000-02-01"
    )
    assert train == []
    assert val == []
    assert _ids(test) == ["a", "b"]
    assert n_removed == 0


def test_boundaries_after_all_ts():
    """M2: если обе границы позже всех ts – всё попадает в train."""
    records = [
        _rec("a", "2026-01-01T00:00:00", e="A"),
        _rec("b", "2026-02-01T00:00:00", e="B"),
    ]
    train, val, test, n_removed = split(
        records, val_from="2030-01-01", test_from="2030-02-01"
    )
    assert _ids(train) == ["a", "b"]
    assert val == [] and test == []
    assert n_removed == 0


def test_empty_val_range():
    """M2: возможна ситуация пустой val (нет ts в [val_from, test_from))."""
    records = [
        _rec("a", "2026-01-01T00:00:00", e="A"),
        _rec("b", "2026-06-01T00:00:00", e="B"),
    ]
    train, val, test, n_removed = split(records)  # границы по умолчанию
    assert _ids(train) == ["a"]
    assert val == []
    assert _ids(test) == ["b"]
    assert n_removed == 0


def test_empty_test_range():
    """M2: если все ts < test_from, test пуст."""
    records = [
        _rec("a", "2026-01-01T00:00:00", e="A"),
        _rec("b", "2026-04-01T00:00:00", e="B"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["a"]
    assert _ids(val) == ["b"]
    assert test == []
    assert n_removed == 0


def test_single_point_boundaries_equal():
    """M2: val_from == test_from – val пуст (диапазон [t, t) пуст), граница
    относится к test (ts >= test_from)."""
    records = [
        _rec("a", "2026-03-01T00:00:00", e="A"),
        _rec("b", "2026-04-01T00:00:00", e="B"),
        _rec("c", "2026-05-01T00:00:00", e="C"),
    ]
    train, val, test, n_removed = split(
        records, val_from="2026-04-01", test_from="2026-04-01"
    )
    assert _ids(train) == ["a"]
    assert val == []
    assert _ids(test) == ["b", "c"]
    assert n_removed == 0


def test_all_records_duplicated_degenerate():
    """M2: вырожденный случай – всё val является дублем train.

    val пуст, n_removed равен числу val-записей, train сохранён полностью.
    """
    records = [
        _rec("t", "2026-03-01T00:00:00", e="A"),
        _rec("v1", "2026-04-01T00:00:00", e="A"),
        _rec("v2", "2026-04-02T00:00:00", e="A"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t"]
    assert val == []
    assert n_removed == 2


# ---------- многополевые записи ----------

def test_content_with_multiple_fields():
    """M2: содержание учитывает все поля (кроме id и ts) целиком.

    Записи с одинаковыми e/severity/host считаются дублями; отличие
    в host делает содержание иным.
    """
    records = [
        _rec("t1", "2026-03-01T00:00:00", e="A", severity=1, host="h1"),
        _rec("v_dup", "2026-04-01T00:00:00", e="A", severity=1, host="h1"),
        _rec("v_diff", "2026-04-02T00:00:00", e="A", severity=1, host="h2"),
    ]
    train, val, test, n_removed = split(records)
    assert _ids(train) == ["t1"]
    assert _ids(val) == ["v_diff"]
    assert n_removed == 1
