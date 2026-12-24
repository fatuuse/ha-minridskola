"""Calendar platform: all lessons for the child."""

from __future__ import annotations

from datetime import datetime
from typing import Final

from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEntityDescription,
    CalendarEvent,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .const import CONF_TACK_UP_MINUTES, DOMAIN, TACK_UP_MINUTES
from .coordinator import MinRidskolaConfigEntry, MinRidskolaCoordinator
from .entity import MinRidskolaEntity
from .summaries import THEORY_KIND, Lesson, TackUp, tack_up_slots

PARALLEL_UPDATES = 0

# The calendar platform reads calendar-specific fields (e.g. initial_color).
LESSONS = CalendarEntityDescription(key="lessons", translation_key="lessons")

# Event titles live in translations under selector.event_title.options.<key>.
TITLE_PREFIX: Final = f"component.{DOMAIN}.selector.event_title.options."


def event_title(lesson: Lesson, titles: dict[str, str]) -> str:
    """Translated event title for a lesson."""

    def tr(key: str) -> str:
        return titles.get(TITLE_PREFIX + key, key)

    if lesson.cancelled:
        return tr("cancelled")
    if lesson.kind == THEORY_KIND:
        return tr("theory")
    if lesson.kind:
        # Any other kind is the site's own text.
        return f"{tr('lesson')} ({lesson.kind})"
    return tr("lesson")


def to_event(lesson: Lesson, titles: dict[str, str]) -> CalendarEvent:
    """Convert a lesson to a calendar event."""
    parts = [p for p in (lesson.instructor, lesson.horse) if p]
    return CalendarEvent(
        start=lesson.start,
        end=lesson.end,
        summary=event_title(lesson, titles),
        description="\n".join(x for x in (", ".join(parts), lesson.note) if x) or None,
        location=lesson.location,
        uid=lesson.lesson_id,
    )


def tack_up_event(slot: TackUp, titles: dict[str, str]) -> CalendarEvent:
    """Calendar event for tacking up the horse before a lesson."""
    return CalendarEvent(
        start=slot.start,
        end=slot.end,
        summary=titles.get(TITLE_PREFIX + "tack_up", "tack_up"),
        description=slot.lesson.horse,
        location=slot.lesson.location,
        uid=f"{slot.lesson.lesson_id}_tack_up",
    )


def calendar_events(
    lessons: list[Lesson], titles: dict[str, str], tack_up_minutes: int
) -> list[CalendarEvent]:
    """All calendar events: the lessons and a tack-up event before each riding lesson."""
    events = [to_event(lesson, titles) for lesson in lessons]
    if tack_up_minutes > 0:
        events += [
            tack_up_event(slot, titles)
            for slot in tack_up_slots(lessons, tack_up_minutes)
        ]
    return sorted(events, key=lambda e: e.start)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinRidskolaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the lesson calendar."""
    titles = await async_get_translations(
        hass, hass.config.language, "selector", {DOMAIN}
    )
    async_add_entities([LessonCalendar(entry.runtime_data, titles)])


class LessonCalendar(MinRidskolaEntity, CalendarEntity):
    """All lessons for the child, with a tack-up event before each riding lesson."""

    _clock_dependent = True

    def __init__(
        self, coordinator: MinRidskolaCoordinator, titles: dict[str, str]
    ) -> None:
        self._titles = titles
        self._tack_up_minutes = int(
            coordinator.config_entry.options.get(CONF_TACK_UP_MINUTES, TACK_UP_MINUTES)
        )
        self._event: CalendarEvent | None = None
        super().__init__(coordinator, LESSONS)

    def _update_from_data(self) -> None:
        # The current or next event that has not ended (tack-up or lesson).
        now = dt_util.now()
        lessons = [
            lesson
            for lesson in self.coordinator.data or []
            if not lesson.cancelled and lesson.end > now
        ]
        events = calendar_events(lessons, self._titles, self._tack_up_minutes)
        upcoming = [e for e in events if e.end > now]
        self._event = upcoming[0] if upcoming else None

    def _snapshot(self) -> tuple[object, ...]:
        return (self._event,)

    @property
    def event(self) -> CalendarEvent | None:
        return self._event

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [
            event
            for event in calendar_events(
                self.coordinator.data or [], self._titles, self._tack_up_minutes
            )
            if event.start < end_date and event.end > start_date
        ]
