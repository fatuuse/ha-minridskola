"""Base entity."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Final

from homeassistant.core import callback
from homeassistant.helpers.device_registry import ChildDeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_CHILD_NAME
from .coordinator import MinRidskolaCoordinator
from .devices import child_base_id, child_identifier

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
        self._attr_unique_id = f"{child_base_id(entry)}_{description.key}"
        # Entity IDs follow Home Assistant's own format (Settings > System >
        # Entity ID format). The rider is a child device of the "Min Ridskola"
        # parent device, so the default format gives e.g.
        # sensor.min_ridskola_<child>_next_lesson.
        self._attr_device_info = ChildDeviceInfo(
            identifiers={child_identifier(entry)},
            parent_device_id=coordinator.parent_device_id,
            name=entry.data[CONF_CHILD_NAME],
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
