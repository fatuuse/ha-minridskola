"""Button platform: refresh data now."""

from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import MinRidskolaConfigEntry
from .entity import MinRidskolaEntity

_LOGGER = logging.getLogger(__name__)

PARALLEL_UPDATES = 1

REFRESH = ButtonEntityDescription(key="refresh", translation_key="refresh")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MinRidskolaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the refresh button."""
    async_add_entities([RefreshButton(entry.runtime_data, REFRESH)])


class RefreshButton(MinRidskolaEntity, ButtonEntity):
    """Fetch new data now."""

    # Stay pressable after a failed update so the user can retry.
    _attr_available = True

    @property
    def available(self) -> bool:
        return self._attr_available

    async def async_press(self) -> None:
        _LOGGER.debug("[schedule] Refresh button pressed")
        await self.coordinator.async_force_refresh()
        if not self.coordinator.last_update_success:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="refresh_failed"
            )
