"""Pure helpers and data models. No Home Assistant imports (testable)."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Final


class DayStatus(StrEnum):
    """Status of one date on the cancellations page."""

    NORMAL = "normal"
    THEORY = "theory"
    CANCELLED = "cancelled"
    CLOSED = "closed"


THEORY_KIND: Final = "TEORI"


@dataclass(frozen=True)
class School:
    school_id: str
    name: str


@dataclass(frozen=True)
class Child:
    child_id: str
    name: str


@dataclass(frozen=True)
class Lesson:
    lesson_id: str
    start: datetime
    end: datetime
    kind: str | None = None  # e.g. TEORI; the calendar builds a translated title
    instructor: str | None = None
    horse: str | None = None
    location: str | None = None
    cancelled: bool = False
    note: str | None = None  # message from the instructor


@dataclass(frozen=True)
class HistoryEntry:
    """One attended week from 'Narvarohistorik'."""

    year: int
    week: int  # ISO week
    horse: str | None = None
    level: str | None = None
    kind: str | None = None  # e.g. TEORI


@dataclass(frozen=True)
class WeeklyLesson:
    """A recurring booked lesson (the site lists weekday + time, not dates)."""

    lesson_id: str
    weekday: int  # Monday = 0
    start_time: time
    end_time: time
    place: str | None = None
    instructor: str | None = None
    horse: str | None = None
    kind: str | None = None  # e.g. TEORI
    note: str | None = None
    key: str = ""  # raw id for the detail page URL (contains padding spaces)
    period_start: date | None = None
    period_end: date | None = None
    message: str | None = None  # message from the instructor
    history: tuple[HistoryEntry, ...] = ()
    # Per-date status from the cancellations page
    days: tuple[tuple[date, DayStatus], ...] = ()


@dataclass(frozen=True)
class LessonDetail:
    """Data from a lesson's detail and cancellations pages."""

    period_start: date | None = None
    period_end: date | None = None
    message: str | None = None
    days: tuple[tuple[date, DayStatus], ...] = ()


def with_detail(lesson: WeeklyLesson, detail: LessonDetail) -> WeeklyLesson:
    """Return the weekly lesson with data from its detail pages."""
    return replace(
        lesson,
        period_start=detail.period_start,
        period_end=detail.period_end,
        message=detail.message,
        days=detail.days,
    )


_WEEK_REF_RE = re.compile(r"\b(?:v|vecka)\s*(\d{1,2})\b", re.IGNORECASE)


def _message_applies(message: str | None, week: int) -> bool:
    """A message that names week numbers only applies to those weeks."""
    if not message:
        return False
    weeks = {int(m) for m in _WEEK_REF_RE.findall(message)}
    return not weeks or week in weeks


def expand_weekly(
    weekly: list[WeeklyLesson], now: datetime, weeks: int = 8
) -> list[Lesson]:
    """Expand weekly lessons into dated lessons from today and `weeks` weeks ahead.

    Occurrences are limited to the lesson period (from the detail page) when known.
    Per-date status (closed, theory, cancelled) comes from the cancellations page.
    """
    today = now.date()
    result: list[Lesson] = []
    for offset in range(weeks * 7):
        day = today + timedelta(days=offset)
        for w in weekly:
            if w.weekday != day.weekday():
                continue
            if (w.period_start and day < w.period_start) or (
                w.period_end and day > w.period_end
            ):
                continue
            status = dict(w.days).get(day)
            if status is DayStatus.CLOSED:
                continue
            if w.days:
                # The cancellations page lists every date in the period, so it is
                # the source for the lesson type of that date.
                kind = THEORY_KIND if status is DayStatus.THEORY else None
            elif day.isocalendar()[:2] == today.isocalendar()[:2]:
                # Without that page the site only shows this week's kind.
                kind = w.kind
            else:
                kind = None
            week = day.isocalendar().week
            result.append(
                Lesson(
                    lesson_id=f"{w.lesson_id}_{day.isoformat()}",
                    start=datetime.combine(day, w.start_time, tzinfo=now.tzinfo),
                    end=datetime.combine(day, w.end_time, tzinfo=now.tzinfo),
                    kind=kind,
                    instructor=w.instructor,
                    horse=w.horse,
                    location=w.place,
                    cancelled=status is DayStatus.CANCELLED,
                    note=w.message if _message_applies(w.message, week) else None,
                )
            )
    return sorted(result, key=lambda l: l.start)


def upcoming(
    lessons: list[Lesson], now: datetime, days: int | None = None
) -> list[Lesson]:
    """Return non-cancelled lessons that have not ended, sorted by start."""
    result = [l for l in lessons if not l.cancelled and l.end > now]
    if days is not None:
        limit = now + timedelta(days=days)
        result = [l for l in result if l.start <= limit]
    return sorted(result, key=lambda l: l.start)


def next_lesson(lessons: list[Lesson], now: datetime) -> Lesson | None:
    """Return the next (or ongoing) lesson."""
    items = upcoming(lessons, now)
    return items[0] if items else None


_SLACK: Final = timedelta(minutes=1)


def refresh_points(
    lessons: list[Lesson], lead: int, after: int, every: int
) -> list[tuple[datetime, str]]:
    """Refresh times around each lesson that is not cancelled, with a label.

    Every `every` minutes from `lead` minutes before the start, and exactly
    `after` minutes after the end (the last one).
    """
    points: list[tuple[datetime, str]] = []
    step = timedelta(minutes=every)
    for lesson in lessons:
        if lesson.cancelled:
            continue
        last = lesson.end + timedelta(minutes=after)
        point = lesson.start - timedelta(minutes=lead)
        label = f"first before lesson {lesson.start:%Y-%m-%d %H:%M}"
        while point < last - _SLACK:
            points.append((point, label))
            point += step
            label = f"keep-alive for lesson {lesson.start:%Y-%m-%d %H:%M}"
        points.append((last, f"last after lesson {lesson.start:%Y-%m-%d %H:%M}"))
    return sorted(points)


def next_refresh(
    lessons: list[Lesson],
    now: datetime,
    idle: timedelta = timedelta(hours=24),
    lead: int = 60,
    after: int = 30,
    every: int = 15,
) -> tuple[timedelta, str]:
    """Delay until the next refresh and what it is for (at most `idle`)."""
    # Points within a minute count as passed, so a timer firing a little late
    # does not schedule the same point again.
    upcoming_points = [
        (p, label)
        for p, label in refresh_points(lessons, lead, after, every)
        if p > now + _SLACK
    ]
    if not upcoming_points or upcoming_points[0][0] - now > idle:
        return idle, "daily"
    point, label = upcoming_points[0]
    return point - now, label


def next_update_delay(
    lessons: list[Lesson],
    now: datetime,
    idle: timedelta = timedelta(hours=24),
    lead: int = 60,
    after: int = 30,
    every: int = 15,
) -> timedelta:
    """Delay until the next refresh: the next point around a lesson, at most `idle`."""
    return next_refresh(lessons, now, idle, lead, after, every)[0]


def in_session_window(
    lessons: list[Lesson], now: datetime, lead: int = 60, after: int = 30
) -> bool:
    """True from `lead` minutes before a lesson until its last refresh.

    The session is kept open in this window; at the last refresh (`after`
    minutes after the end) it is False, so the client signs out.
    """
    return any(
        not lesson.cancelled
        and lesson.start - timedelta(minutes=lead) - _SLACK
        <= now
        < lesson.end + timedelta(minutes=after) - _SLACK
        for lesson in lessons
    )


def is_details_refresh(
    lessons: list[Lesson], now: datetime, lead: int = 60, margin: int = 5
) -> bool:
    """True at the first refresh before a lesson (`lead` minutes before start)."""
    return any(
        not lesson.cancelled
        and abs(lesson.start - timedelta(minutes=lead) - now)
        <= timedelta(minutes=margin)
        for lesson in lessons
    )


def lesson_ended_since(
    lessons: list[Lesson], since: datetime | None, now: datetime, after: int = 0
) -> bool:
    """True if a lesson (not cancelled) ended after `since`, at least `after` min ago."""
    return any(
        not lesson.cancelled
        and lesson.end + timedelta(minutes=after) - _SLACK <= now
        and (since is None or lesson.end > since)
        for lesson in lessons
    )
