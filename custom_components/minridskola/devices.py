"""Devices: a parent device per riding school and a child device per rider.

Home Assistant's default entity ID format includes the parent device of a child
device, so entities get IDs such as sensor.min_ridskola_<child>_next_lesson.
"""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_CHILD_ID,
    CONF_SCHOOL_ID,
    CONF_SCHOOL_NAME,
    DOMAIN,
    PARENT_DEVICE_NAME,
)

_LOGGER = logging.getLogger(__name__)


def child_base_id(entry: ConfigEntry) -> str:
    """Base of the unique IDs for one child's entities."""
    return f"{entry.data[CONF_SCHOOL_ID]}_{entry.data[CONF_CHILD_ID]}"


def parent_identifier(entry: ConfigEntry) -> tuple[str, str]:
    """Identifier of the parent device (the riding school)."""
    return (DOMAIN, f"school_{entry.data[CONF_SCHOOL_ID]}")


def child_identifier(entry: ConfigEntry) -> tuple[str, str]:
    """Identifier of the child device (the rider)."""
    return (DOMAIN, f"{child_base_id(entry)}_rider")


def legacy_identifier(entry: ConfigEntry) -> tuple[str, str]:
    """Identifier of the regular device used before child devices (0.3.3 and older)."""
    return (DOMAIN, child_base_id(entry))


@callback
def async_register_parent_device(hass: HomeAssistant, entry: ConfigEntry) -> str:
    """Create the parent device and return its device id."""
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={parent_identifier(entry)},
        name=PARENT_DEVICE_NAME,
        manufacturer=entry.data[CONF_SCHOOL_NAME],
        model="Min Ridskola",
        entry_type=dr.DeviceEntryType.SERVICE,
    )
    return device.id


@callback
def async_remove_legacy_device(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove the old regular device once its entities have moved to the child.

    Call after the platforms are set up. Entities keep their entity IDs; only a
    device left without entities is removed.
    """
    try:
        device_id = dr.async_get_device_id_by_identifier(
            hass, legacy_identifier(entry), config_entry_id=entry.entry_id
        )
    except ValueError:
        return
    entities = er.async_entries_for_device(
        er.async_get(hass), device_id, include_disabled_entities=True
    )
    if entities:
        _LOGGER.debug(
            "[setup] Old device still has %d entities, not removed", len(entities)
        )
        return
    dr.async_get(hass).async_remove_device(device_id)
    _LOGGER.debug("[setup] Removed old device (entities moved to child device)")
