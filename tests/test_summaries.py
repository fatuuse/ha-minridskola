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


def _delay(lessons: list[Lesson], now: datetime = NOW) -> timedelta:
    return summaries.next_update_delay(
        lessons, now, idle=timedelta(hours=24), lead=60, after=30, every=15
    )


def test_delay_idle_without_lessons() -> None:
    assert _delay([]) == timedelta(hours=24)


def test_refresh_points_keep_session_alive() -> None:
    lesson = _lesson("x", 3)  # 15:00-16:00
    points = summaries.refresh_points([lesson], lead=60, after=30, every=15)
    offsets = [int((p - lesson.start).total_seconds() // 60) for p, _ in points]
    assert offsets == [-60, -45, -30, -15, 0, 15, 30, 45, 60, 75, 90]
    labels = [label.split(" ")[0] for _, label in points]
    assert labels == ["first"] + ["keep-alive"] * 9 + ["last"]


def test_next_refresh_label() -> None:
    lesson = _lesson("x", 3)
    _, purpose = summaries.next_refresh([lesson], NOW, lead=60, after=30, every=15)
    assert purpose.startswith("first before lesson")
    _, purpose = summaries.next_refresh([], NOW)
    assert purpose == "daily"


def test_delay_around_lesson() -> None:
    lesson = _lesson("x", 3)  # 15:00-16:00
    assert _delay([lesson]) == timedelta(hours=2)  # 60 min before the start
    assert _delay([lesson], NOW + timedelta(hours=2)) == timedelta(minutes=15)
    end_30 = NOW + timedelta(hours=4, minutes=30)
    assert _delay([lesson], end_30) == timedelta(hours=24)  # window over


def test_delay_ignores_cancelled_and_late_timer() -> None:
    assert _delay([_lesson("c", 3, cancelled=True)]) == timedelta(hours=24)
    late = NOW + timedelta(hours=2, seconds=30)  # fired 30 s late at -60
    assert _delay([_lesson("x", 3)], late) == timedelta(minutes=14, seconds=30)


def test_delay_capped_by_idle() -> None:
    assert _delay([_lesson("far", 72)]) == timedelta(hours=24)


def test_session_window() -> None:
    lesson = _lesson("x", 3)  # 15:00-16:00
    inside = [NOW + timedelta(hours=2), NOW + timedelta(hours=4, minutes=15)]
    outside = [NOW, NOW + timedelta(hours=4, minutes=30)]  # last point signs out
    assert all(summaries.in_session_window([lesson], t) for t in inside)
    assert not any(summaries.in_session_window([lesson], t) for t in outside)
    cancelled = _lesson("c", 3, cancelled=True)
    assert not summaries.in_session_window([cancelled], NOW + timedelta(hours=2))


def test_details_refresh_only_first_point() -> None:
    lesson = _lesson("x", 3)
    assert summaries.is_details_refresh([lesson], NOW + timedelta(hours=2))
    assert not summaries.is_details_refresh(
        [lesson], NOW + timedelta(hours=2, minutes=15)
    )


def test_history_only_at_last_point() -> None:
    lesson = _lesson("x", 3)  # ends NOW + 4 h
    end_15 = NOW + timedelta(hours=4, minutes=15)
    end_30 = NOW + timedelta(hours=4, minutes=30)
    assert not summaries.lesson_ended_since([lesson], NOW, end_15, after=30)
    assert summaries.lesson_ended_since([lesson], NOW, end_30, after=30)
    assert not summaries.lesson_ended_since([lesson], end_30, end_30, after=30)
    cancelled = _lesson("c", 3, cancelled=True)
    assert not summaries.lesson_ended_since([cancelled], NOW, end_30, after=30)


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
