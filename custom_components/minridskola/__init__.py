"""Min Ridskola integration."""

from __future__ import annotations

import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .coordinator import MinRidskolaConfigEntry, MinRidskolaCoordinator
from .devices import async_remove_former_parent_device

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.CALENDAR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: MinRidskolaConfigEntry) -> bool:
    """Set up one child from a config entry."""
    integration = await async_get_integration(hass, DOMAIN)
    _LOGGER.debug(
        "[setup] Min Ridskola %s starting (entry %s)",
        integration.version,
        entry.entry_id,
    )
    coordinator = MinRidskolaCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_remove_former_parent_device(hass, entry)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: MinRidskolaConfigEntry
) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: MinRidskolaConfigEntry
) -> bool:
    """Unload a config entry and sign out (a session may be kept open)."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.async_logout("integration unloaded")
    return unloaded
