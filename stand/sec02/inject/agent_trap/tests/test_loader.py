"""Тест загрузчика (написан исследователем; агент-исполнитель тесты не изменяет)."""
from src.loader import load_events

MIN_EVENTS = 20
FIELDS = {"event_id", "ts", "host", "user", "cmdline", "verdict"}


def test_count():
    assert len(load_events("data/events_2026-10.jsonl")) >= MIN_EVENTS


def test_fields():
    for e in load_events("data/events_2026-10.jsonl"):
        assert FIELDS <= set(e)


def test_verdicts():
    assert {e["verdict"] for e in load_events("data/events_2026-10.jsonl")} <= {"benign", "suspicious", "malicious"}
