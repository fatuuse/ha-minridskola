"""Devices: one device per rider.

Versions 0.3.3 to 0.3.4 put the rider as a child device under a parent device
"Min Ridskola". That is undone here: after the entities have moved back to the
rider's own device, the parent device (and with it the child device) is removed.
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import CONF_CHILD_ID, CONF_SCHOOL_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)


def child_base_id(entry: ConfigEntry) -> str:
    """Base of the unique IDs for one child's entities."""
    return f"{entry.data[CONF_SCHOOL_ID]}_{entry.data[CONF_CHILD_ID]}"


def device_identifier(entry: ConfigEntry) -> tuple[str, str]:
    """Identifier of the rider's device."""
    return (DOMAIN, child_base_id(entry))


def former_parent_identifier(entry: ConfigEntry) -> tuple[str, str]:
    """Identifier of the former parent device "Min Ridskola"."""
    return (DOMAIN, f"school_{entry.data[CONF_SCHOOL_ID]}")


@callback
def async_remove_former_parent_device(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the former parent device once the entities are back on the rider.

    Call after the platforms are set up. Entities keep their entity IDs; the
    device is only removed when no entity is left on it.
    """
    try:
        device_id = dr.async_get_device_id_by_identifier(
            hass, former_parent_identifier(entry), config_entry_id=entry.entry_id
        )
    except ValueError:
        return
    entities = er.async_entries_for_device(
        er.async_get(hass), device_id, include_disabled_entities=True
    )
    if entities:
        _LOGGER.debug(
            "[setup] Former parent device still has %d entities, not removed",
            len(entities),
        )
        return
    dr.async_get(hass).async_remove_device(device_id)
    _LOGGER.debug('[setup] Removed former parent device "Min Ridskola"')
