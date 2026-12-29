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
        lessons, now, idle=timedelta(hours=48), lead=60, after=30
    )


def test_delay_routine_without_lessons() -> None:
    assert _delay([]) == timedelta(hours=48)


def test_refresh_points_before_and_after() -> None:
    lesson = _lesson("x", 3)  # 15:00-16:00
    points = summaries.refresh_points([lesson], lead=60, after=30)
    offsets = [int((p - lesson.start).total_seconds() // 60) for p, _ in points]
    assert offsets == [-60, 90]
    assert [label.split(" ")[0] for _, label in points] == ["before", "after"]


def test_delay_around_lesson() -> None:
    lesson = _lesson("x", 3)  # 15:00-16:00
    assert _delay([lesson]) == timedelta(hours=2)  # 60 min before the start
    at_lead = NOW + timedelta(hours=2)
    assert _delay([lesson], at_lead) == timedelta(hours=2, minutes=30)  # 16:30
    after = NOW + timedelta(hours=4, minutes=30)
    assert _delay([lesson], after) == timedelta(hours=48)


def test_delay_ignores_cancelled_and_late_timer() -> None:
    assert _delay([_lesson("c", 3, cancelled=True)]) == timedelta(hours=48)
    late = NOW + timedelta(hours=2, seconds=30)  # fired 30 s late at -60
    assert _delay([_lesson("x", 3)], late) == timedelta(hours=2, minutes=29, seconds=30)


def test_routine_refresh_on_lesson_day_is_skipped() -> None:
    # Routine refresh would be 2 days later at 12:00; a lesson that day at
    # 17:00 has its first point at 16:00, which replaces the routine one.
    lesson = _lesson("x", 48 + 5)
    delay, purpose = summaries.next_refresh([lesson], NOW, idle=timedelta(hours=48))
    assert delay == timedelta(hours=48 + 4)
    assert purpose.startswith("before lesson")


def test_routine_refresh_before_far_lesson() -> None:
    lesson = _lesson("far", 24 * 5)
    delay, purpose = summaries.next_refresh([lesson], NOW, idle=timedelta(hours=48))
    assert delay == timedelta(hours=48)
    assert purpose == "routine"


def test_details_refresh_from_lead_until_start() -> None:
    lesson = _lesson("x", 3)  # starts NOW + 3 h
    assert not summaries.is_details_refresh([lesson], NOW + timedelta(hours=1))
    assert summaries.is_details_refresh([lesson], NOW + timedelta(hours=2))
    # A retry after a failed refresh still reads the details before the lesson.
    assert summaries.is_details_refresh([lesson], NOW + timedelta(hours=2, minutes=15))
    assert not summaries.is_details_refresh([lesson], NOW + timedelta(hours=3))
    cancelled = _lesson("c", 3, cancelled=True)
    assert not summaries.is_details_refresh([cancelled], NOW + timedelta(hours=2))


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
    # A message without week numbers belongs to the next lesson only.
    assert by_key[("b", "2026-11-30")].note == "Ta med hjälm"
    assert by_key[("b", "2026-12-07")].note is None


def test_message_after_lesson_moves_to_next_and_named_week() -> None:
    message = "Idag har vi hoppning.\n\nNästa vecka v.52 är det julavslutning :)"
    assert summaries.message_weeks(message) == {52}
    w = WeeklyLesson("a", 0, time(17, 15), time(18, 15), message=message)
    evening = datetime(2026, 12, 14, 18, 30, tzinfo=UTC)  # week 51, lesson ended
    res = {r.start.date().isoformat(): r for r in summaries.expand_weekly([w], evening)}
    assert res["2026-12-14"].note is None  # ended
    assert res["2026-12-21"].note == message  # next lesson, and week 52
    assert res["2026-12-28"].note is None
    assert summaries.message_weeks("Kunskapsvecka v 49, vecka 50 och v51") == {
        49,
        50,
        51,
    }


def test_missing_history_weeks() -> None:
    ended = _lesson("x", -3)  # ended 2 h ago, ISO week of NOW
    iso = NOW.isocalendar()
    week = (iso.year, iso.week)
    assert summaries.missing_history_weeks([ended], [], NOW) == {week}
    present = [summaries.HistoryEntry(iso.year, iso.week, horse="Testhäst")]
    assert summaries.missing_history_weeks([ended], present, NOW) == set()
    old = _lesson("old", -24 * 9)
    assert summaries.missing_history_weeks([old], [], NOW) == set()  # too old
    future = _lesson("f", 3)
    cancelled = _lesson("c", -3, cancelled=True)
    assert summaries.missing_history_weeks([future, cancelled], [], NOW) == set()


def test_tack_up_before_riding_lessons_only() -> None:
    riding = _lesson("r", 3)
    theory = Lesson("t", riding.start, riding.end, kind="TEORI")
    cancelled = _lesson("c", 5, cancelled=True)
    slots = summaries.tack_up_slots([riding, theory, cancelled], minutes=30)
    assert len(slots) == 1
    assert slots[0].start == riding.start - timedelta(minutes=30)
    assert slots[0].end == riding.start
