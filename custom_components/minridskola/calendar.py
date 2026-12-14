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

from .const import DOMAIN
from .coordinator import MinRidskolaConfigEntry, MinRidskolaCoordinator
from .entity import MinRidskolaEntity
from .summaries import THEORY_KIND, Lesson, next_lesson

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
    """All lessons for the child."""

    _clock_dependent = True

    def __init__(
        self, coordinator: MinRidskolaCoordinator, titles: dict[str, str]
    ) -> None:
        self._titles = titles
        self._event: CalendarEvent | None = None
        super().__init__(coordinator, LESSONS)

    def _update_from_data(self) -> None:
        lesson = next_lesson(self.coordinator.data or [], dt_util.now())
        self._event = to_event(lesson, self._titles) if lesson else None

    def _snapshot(self) -> tuple[object, ...]:
        return (self._event,)

    @property
    def event(self) -> CalendarEvent | None:
        return self._event

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        return [
            to_event(lesson, self._titles)
            for lesson in self.coordinator.data or []
            if lesson.start < end_date and lesson.end > start_date
        ]
