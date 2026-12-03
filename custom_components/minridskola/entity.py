"""Base entity."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_CHILD_ID,
    CONF_CHILD_NAME,
    CONF_SCHOOL_ID,
    CONF_SCHOOL_NAME,
    DOMAIN,
)
from .coordinator import MinRidskolaCoordinator

# Values such as "next lesson" change when a lesson ends, without new data.
# They are recomputed locally (no network) on this interval.
CLOCK_INTERVAL: Final = timedelta(minutes=1)


class MinRidskolaEntity(CoordinatorEntity[MinRidskolaCoordinator]):
    """Base entity: state is computed in _update_from_data, never in properties."""

    _attr_has_entity_name = True
    _clock_dependent = False

    def __init__(
        self, coordinator: MinRidskolaCoordinator, description: EntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        base_id = f"{entry.data[CONF_SCHOOL_ID]}_{entry.data[CONF_CHILD_ID]}"
        self._attr_unique_id = f"{base_id}_{description.key}"
        # Entity id starts with the domain (e.g. sensor.minridskola_next_lesson)
        # instead of the child's name. Only applies when the entity is first created.
        self._attr_suggested_object_id = f"{DOMAIN}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, base_id)},
            name=entry.data[CONF_CHILD_NAME],
            manufacturer=entry.data[CONF_SCHOOL_NAME],
            model="Min Ridskola",
        )
        self._update_from_data()

    def _update_from_data(self) -> None:
        """Set _attr_* values from coordinator data. Override in subclasses."""

    def _snapshot(self) -> tuple[object, ...]:
        return ()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if self._clock_dependent:
            self.async_on_remove(
                async_track_time_interval(self.hass, self._async_tick, CLOCK_INTERVAL)
            )

    @callback
    def _async_tick(self, _now: datetime) -> None:
        before = self._snapshot()
        self._update_from_data()
        if self._snapshot() != before:
            self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_from_data()
        super()._handle_coordinator_update()
