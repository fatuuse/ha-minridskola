"""Sensor platform."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .coordinator import MinRidskolaConfigEntry, MinRidskolaCoordinator
from .entity import MinRidskolaEntity
from .summaries import HistoryEntry, Lesson, next_lesson, upcoming

PARALLEL_UPDATES = 0

type Attributes = dict[str, str | list[str] | None]


def _fmt_history(entry: HistoryEntry) -> str:
    what = entry.kind or " - ".join(x for x in (entry.horse, entry.level) if x)
    return f"{entry.year}-{entry.week:02d}: {what}"


def _latest_horse(coordinator: MinRidskolaCoordinator) -> HistoryEntry | None:
    return next((h for h in coordinator.history if h.horse), None)


def _next_value(c: MinRidskolaCoordinator, now: datetime) -> datetime | None:
    lesson = next_lesson(c.data or [], now)
    return lesson.start if lesson else None


def _next_attrs(c: MinRidskolaCoordinator, now: datetime) -> Attributes | None:
    lesson: Lesson | None = next_lesson(c.data or [], now)
    if lesson is None:
        return None
    return {
        "kind": lesson.kind,
        "end": lesson.end.isoformat(),
        "instructor": lesson.instructor,
        "horse": lesson.horse,
        "location": lesson.location,
        "message": lesson.note,
    }


def _horse_value(c: MinRidskolaCoordinator, _now: datetime) -> str | None:
    latest = _latest_horse(c)
    return latest.horse if latest else None


def _horse_attrs(c: MinRidskolaCoordinator, _now: datetime) -> Attributes | None:
    latest = _latest_horse(c)
    if latest is None:
        return None
    return {
        "week": f"{latest.year}-{latest.week:02d}",
        "level": latest.level,
        "history": [_fmt_history(h) for h in c.history[:10]],
    }


@dataclass(frozen=True, kw_only=True)
class MinRidskolaSensorDescription(SensorEntityDescription):
    """Sensor description with functions that compute state from coordinator data."""

    value_fn: Callable[[MinRidskolaCoordinator, datetime], StateType | datetime]
    attrs_fn: Callable[[MinRidskolaCoordinator, datetime], Attributes | None] = (
        lambda _c, _n: None
    )
    clock_dependent: bool = False


SENSORS: tuple[MinRidskolaSensorDescription, ...] = (
    MinRidskolaSensorDescription(
        key="next_lesson",
        translation_key="next_lesson",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_next_value,
        attrs_fn=_next_attrs,
        clock_dependent=True,
    ),
    MinRidskolaSensorDescription(
        key="upcoming_count",
        translation_key="upcoming_count",
        value_fn=lambda c, now: len(upcoming(c.data or [], now)),
        clock_dependent=True,
    ),
    MinRidskolaSensorDescription(
        key="last_horse",
        translation_key="last_horse",
        value_fn=_horse_value,
        attrs_fn=_horse_attrs,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinRidskolaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors."""
    async_add_entities(
        MinRidskolaSensor(entry.runtime_data, description) for description in SENSORS
    )


class MinRidskolaSensor(MinRidskolaEntity, SensorEntity):
    """Sensor whose state is computed from coordinator data by its description."""

    entity_description: MinRidskolaSensorDescription

    def __init__(
        self,
        coordinator: MinRidskolaCoordinator,
        description: MinRidskolaSensorDescription,
    ) -> None:
        self._clock_dependent = description.clock_dependent
        super().__init__(coordinator, description)

    def _update_from_data(self) -> None:
        now = dt_util.now()
        self._attr_native_value = self.entity_description.value_fn(
            self.coordinator, now
        )
        # Home Assistant expects a dict here; no attributes = empty dict.
        self._attr_extra_state_attributes = (
            self.entity_description.attrs_fn(self.coordinator, now) or {}
        )

    def _snapshot(self) -> tuple[object, ...]:
        return (self._attr_native_value, self._attr_extra_state_attributes)
