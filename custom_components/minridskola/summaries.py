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


# "v 49", "v.52", "v52", "vecka 49"
_WEEK_REF_RE = re.compile(r"\b(?:v|vecka)\.?\s*(\d{1,2})\b", re.IGNORECASE)


def message_weeks(message: str | None) -> set[int]:
    """Week numbers named in an instructor message."""
    return {int(m) for m in _WEEK_REF_RE.findall(message or "")}


def expand_weekly(
    weekly: list[WeeklyLesson], now: datetime, weeks: int = 8
) -> list[Lesson]:
    """Expand weekly lessons into dated lessons from today and `weeks` weeks ahead.

    Occurrences are limited to the lesson period (from the detail page) when known.
    Per-date status (closed, theory, cancelled) comes from the cancellations page.
    """
    today = now.date()
    result: list[Lesson] = []
    # The site shows one current message per lesson. It belongs to the next
    # lesson that has not ended, and to lessons in weeks the message names.
    message_given: set[str] = set()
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
            end = datetime.combine(day, w.end_time, tzinfo=now.tzinfo)
            note = None
            if w.message and (
                week in message_weeks(w.message)
                or (end > now and w.lesson_id not in message_given)
            ):
                note = w.message
            if w.message and end > now:
                message_given.add(w.lesson_id)
            result.append(
                Lesson(
                    lesson_id=f"{w.lesson_id}_{day.isoformat()}",
                    start=datetime.combine(day, w.start_time, tzinfo=now.tzinfo),
                    end=end,
                    kind=kind,
                    instructor=w.instructor,
                    horse=w.horse,
                    location=w.place,
                    cancelled=status is DayStatus.CANCELLED,
                    note=note,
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
    lessons: list[Lesson], lead: int, after: int
) -> list[tuple[datetime, str]]:
    """Refresh times around each lesson that is not cancelled, with a label.

    One `lead` minutes before the start and one `after` minutes after the end.
    """
    points: list[tuple[datetime, str]] = []
    for lesson in lessons:
        if lesson.cancelled:
            continue
        when = f"{lesson.start:%Y-%m-%d %H:%M}"
        points.append((lesson.start - timedelta(minutes=lead), f"before lesson {when}"))
        points.append((lesson.end + timedelta(minutes=after), f"after lesson {when}"))
    return sorted(points)


def next_refresh(
    lessons: list[Lesson],
    now: datetime,
    idle: timedelta = timedelta(hours=48),
    lead: int = 60,
    after: int = 30,
) -> tuple[timedelta, str]:
    """Delay until the next refresh and what it is for.

    The routine refresh comes after `idle`, or earlier for a point around a
    lesson. A routine refresh that would fall on the same day as the next lesson
    point is skipped: that point refreshes anyway.
    """
    # Points within a minute count as passed, so a timer firing a little late
    # does not schedule the same point again.
    upcoming_points = [
        (p, label)
        for p, label in refresh_points(lessons, lead, after)
        if p > now + _SLACK
    ]
    routine = now + idle
    if upcoming_points:
        point, label = upcoming_points[0]
        if point <= routine or point.date() == routine.date():
            return point - now, label
    return idle, "routine"


def next_update_delay(
    lessons: list[Lesson],
    now: datetime,
    idle: timedelta = timedelta(hours=48),
    lead: int = 60,
    after: int = 30,
) -> timedelta:
    """Delay until the next refresh (see next_refresh)."""
    return next_refresh(lessons, now, idle, lead, after)[0]


def is_details_refresh(
    lessons: list[Lesson], now: datetime, lead: int = 60, margin: int = 5
) -> bool:
    """True for a refresh from `lead` minutes before a lesson until it starts.

    The planned refresh is the one `lead` minutes before; a retry after a failed
    refresh also falls in this window, so the details are still read before the
    lesson. `margin` allows a timer that fires a little early.
    """
    return any(
        not lesson.cancelled
        and lesson.start - timedelta(minutes=lead + margin) <= now < lesson.start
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


def missing_history_weeks(
    lessons: list[Lesson],
    history: list[HistoryEntry],
    now: datetime,
    max_age: timedelta = timedelta(days=7),
) -> set[tuple[int, int]]:
    """ISO weeks of recently ended lessons that are not in the history yet.

    The site may register attendance some time after a lesson, so the history
    is read again until the week shows up or `max_age` has passed.
    """
    present = {(h.year, h.week) for h in history}
    missing: set[tuple[int, int]] = set()
    for lesson in lessons:
        if lesson.cancelled or lesson.end > now or now - lesson.end > max_age:
            continue
        iso = lesson.start.isocalendar()
        if (iso.year, iso.week) not in present:
            missing.add((iso.year, iso.week))
    return missing


@dataclass(frozen=True)
class TackUp:
    """Time to tack up the horse before a riding lesson."""

    lesson: Lesson
    start: datetime
    end: datetime


def tack_up_slots(lessons: list[Lesson], minutes: int = 30) -> list[TackUp]:
    """A tack-up slot right before each riding lesson (not cancelled, not theory)."""
    return [
        TackUp(lesson, lesson.start - timedelta(minutes=minutes), lesson.start)
        for lesson in lessons
        if not lesson.cancelled and lesson.kind != THEORY_KIND
    ]
