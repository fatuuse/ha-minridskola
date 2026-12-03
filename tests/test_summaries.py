"""Tests for pure helpers in summaries.py."""

from __future__ import annotations

from datetime import UTC, datetime, time, timedelta

from minridskola import summaries
from minridskola.summaries import Lesson, WeeklyLesson

NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def _lesson(
    lesson_id: str, start_h: float, *, cancelled: bool = False, dur: float = 1
) -> Lesson:
    start = NOW + timedelta(hours=start_h)
    return Lesson(lesson_id, start, start + timedelta(hours=dur), cancelled=cancelled)


LESSONS = [
    _lesson("1", -5),
    _lesson("2", 48),
    _lesson("3", 24, cancelled=True),
    _lesson("4", 3),
    _lesson("5", -0.5),
]


def test_upcoming_skips_ended_and_cancelled() -> None:
    assert [x.lesson_id for x in summaries.upcoming(LESSONS, NOW)] == ["5", "4", "2"]
    assert [x.lesson_id for x in summaries.upcoming(LESSONS, NOW, days=1)] == [
        "5",
        "4",
    ]


def test_next_lesson_includes_ongoing() -> None:
    nxt = summaries.next_lesson(LESSONS, NOW)
    assert nxt is not None
    assert nxt.lesson_id == "5"
    assert summaries.next_lesson([], NOW) is None


def _delay(lessons: list[Lesson]) -> timedelta:
    return summaries.next_update_delay(
        lessons,
        NOW,
        idle=timedelta(hours=24),
        active=timedelta(minutes=15),
        lead=timedelta(hours=1),
    )


def test_delay_idle_without_lessons() -> None:
    assert _delay([]) == timedelta(hours=24)


def test_delay_until_active_window() -> None:
    assert _delay([_lesson("x", 2)]) == timedelta(hours=1)


def test_delay_active_window() -> None:
    assert _delay([_lesson("y", 0.5)]) == timedelta(minutes=15)


def test_kind_and_message_scoped_to_week() -> None:
    monday = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)  # ISO week 49
    a = WeeklyLesson(
        "a",
        0,
        time(17, 15),
        time(18, 15),
        kind="TEORI",
        message="Kunskapsvecka v 49. Under vecka 49 är alla ridlektioner utbytta.",
    )
    b = WeeklyLesson("b", 0, time(18, 15), time(19, 15), message="Ta med hjälm")
    res = summaries.expand_weekly([a, b], monday, weeks=2)
    by_key = {(r.lesson_id.split("_")[0], r.start.date().isoformat()): r for r in res}
    assert by_key[("a", "2026-11-30")].kind == "TEORI"
    assert by_key[("a", "2026-11-30")].note is not None
    assert by_key[("a", "2026-12-07")].kind is None
    assert by_key[("a", "2026-12-07")].note is None
    assert by_key[("b", "2026-12-07")].note == "Ta med hjälm"
