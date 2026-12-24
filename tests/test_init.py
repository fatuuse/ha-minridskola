"""Home Assistant tests: setup, entities, schedule, errors, repairs, diagnostics.

Need pytest-homeassistant-custom-component (skipped without it). The HTTP client
is mocked; no network.
"""

from __future__ import annotations

from collections import deque
from collections.abc import AsyncGenerator, Generator
from datetime import datetime, time, timedelta
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.minridskola.const import (
    CONF_CHILD_ID,
    CONF_CHILD_NAME,
    CONF_PASSWORD,
    CONF_SCHOOL_ID,
    CONF_SCHOOL_NAME,
    CONF_USERNAME,
    DOMAIN,
)
from custom_components.minridskola.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.minridskola.errors import AuthError, ConnectError, ParseError
from custom_components.minridskola.summaries import HistoryEntry, WeeklyLesson

TZ = ZoneInfo("Europe/Stockholm")
# Monday; the lesson is Mondays 17:15-18:15.
NOON = datetime(2026, 11, 30, 12, 0, tzinfo=TZ)
SCHOOL_ID = "1111-1111-1111"
CHILD_ID = "abc123"
ENTRY_DATA = {
    CONF_SCHOOL_ID: SCHOOL_ID,
    CONF_SCHOOL_NAME: "Test Ridskola A, Testort A",
    CONF_USERNAME: "000101-0000",
    CONF_PASSWORD: "test-password",
    CONF_CHILD_ID: CHILD_ID,
    CONF_CHILD_NAME: "Test Child A",
}
WEEKLY = [
    WeeklyLesson(
        "102B 02",
        0,
        time(17, 15),
        time(18, 15),
        place="Lilla ridhuset",
        instructor="Test Lärare",
        key="102B" + " " * 11 + "02",
        history=(HistoryEntry(2026, 48, horse="Testhäst", level="Gul"),),
    )
]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow loading the custom integration."""


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """Replace the HTTP client created by the coordinator."""
    with patch(
        "custom_components.minridskola.coordinator.MinRidskolaClient", autospec=True
    ) as cls:
        client = cls.return_value
        client.async_get_lessons.return_value = WEEKLY
        client.captures = deque()
        client.debug = False
        yield client


@pytest.fixture
async def entry(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, mock_client: MagicMock
) -> AsyncGenerator[MockConfigEntry]:
    """A config entry for one child, unloaded after the test."""
    await hass.config.async_set_time_zone("Europe/Stockholm")
    freezer.move_to(NOON)
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{SCHOOL_ID}_{CHILD_ID}",
        data=ENTRY_DATA,
        title="Test Child A",
    )
    config_entry.add_to_hass(hass)
    yield config_entry
    if config_entry.state is ConfigEntryState.LOADED:
        await hass.config_entries.async_unload(config_entry.entry_id)
        await hass.async_block_till_done()


async def _fire_at(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hour: int, minute: int
) -> None:
    """Move the clock to just after hour:minute and run due timers."""
    # A couple of seconds late, like a real timer (the coordinator adds jitter).
    freezer.move_to(
        datetime(2026, 11, 30, hour, minute, tzinfo=TZ) + timedelta(seconds=2)
    )
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{SCHOOL_ID}_{CHILD_ID}_{key}"
    )
    assert entity_id is not None, key
    return entity_id


async def test_setup_entities_and_unload(
    hass: HomeAssistant, entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    next_lesson = hass.states.get(_entity_id(hass, "sensor", "next_lesson"))
    assert next_lesson is not None
    assert next_lesson.state == "2026-11-30T16:15:00+00:00"
    assert next_lesson.attributes["location"] == "Lilla ridhuset"
    assert next_lesson.attributes["instructor"] == "Test Lärare"

    upcoming = hass.states.get(_entity_id(hass, "sensor", "upcoming_count"))
    assert upcoming is not None
    assert upcoming.state == "8"  # Mondays in the 8 weeks shown

    horse = hass.states.get(_entity_id(hass, "sensor", "last_horse"))
    assert horse is not None
    assert horse.state == "Testhäst"
    assert horse.attributes["week"] == "2026-48"

    calendar = hass.states.get(_entity_id(hass, "calendar", "lessons"))
    assert calendar is not None
    assert calendar.state == "off"  # not during the lesson
    # The next event is tacking up the horse, 30 minutes before the lesson.
    assert calendar.attributes["message"] == "Tack up horse"  # translated title
    assert calendar.attributes["start_time"] == "2026-11-30 16:45:00"

    assert hass.states.get(_entity_id(hass, "button", "refresh")) is not None

    # One device per rider, named after the child.
    entity = er.async_get(hass).async_get(_entity_id(hass, "sensor", "next_lesson"))
    assert entity is not None
    assert entity.device_id is not None
    device = dr.async_get(hass).async_get(entity.device_id)
    assert device is not None
    assert device.name == "Test Child A"

    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_refreshes_around_lesson(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    mock_client: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    await _setup(hass, entry)
    assert mock_client.async_get_lessons.await_count == 1  # at noon

    # Nothing between the setup and 60 minutes before the lesson.
    await _fire_at(hass, freezer, 15, 0)
    assert mock_client.async_get_lessons.await_count == 1

    # 60 minutes before the lesson: details are read.
    await _fire_at(hass, freezer, 16, 15)
    kwargs = mock_client.async_get_lessons.await_args.kwargs
    assert kwargs["refresh_details"] is True
    assert kwargs["refresh_history"] is False
    assert mock_client.async_get_lessons.await_count == 2

    # No refreshes during the lesson.
    await _fire_at(hass, freezer, 17, 45)
    assert mock_client.async_get_lessons.await_count == 2

    # 30 minutes after the end: history is read.
    await _fire_at(hass, freezer, 18, 45)
    kwargs = mock_client.async_get_lessons.await_args.kwargs
    assert kwargs["refresh_details"] is False
    assert kwargs["refresh_history"] is True
    assert mock_client.async_get_lessons.await_count == 3


async def test_former_parent_device_removed_entity_ids_kept(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    # 0.3.3-0.3.4 had a parent device "Min Ridskola" with the rider under it.
    devices = dr.async_get(hass)
    parent = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"school_{SCHOOL_ID}")},
        name="Min Ridskola",
    )
    rider = devices.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, f"{SCHOOL_ID}_{CHILD_ID}_rider")},
        name="Test Child A",
    )
    old_entity = er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        f"{SCHOOL_ID}_{CHILD_ID}_next_lesson",
        config_entry=entry,
        device_id=rider.id,
    )
    await _setup(hass, entry)

    entity = er.async_get(hass).async_get(old_entity.entity_id)
    assert entity is not None  # same entity ID as before
    assert entity.device_id != rider.id  # moved back to the rider's own device
    assert devices.async_get(parent.id) is None  # former parent device removed
    assert hass.states.get(old_entity.entity_id) is not None


async def test_tack_up_length_from_options(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    hass.config_entries.async_update_entry(entry, options={"tack_up_minutes": 0})
    await _setup(hass, entry)
    calendar = hass.states.get(_entity_id(hass, "calendar", "lessons"))
    assert calendar is not None
    assert calendar.attributes["message"] == "Riding lesson"  # tack-up turned off


async def test_auth_error_starts_reauth(
    hass: HomeAssistant, entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    mock_client.async_get_lessons.side_effect = AuthError("refused")
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert any(flow["context"]["source"] == "reauth" for flow in flows)


async def test_connection_error_retries_setup(
    hass: HomeAssistant, entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    mock_client.async_get_lessons.side_effect = ConnectError("down")
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_parse_error_creates_and_clears_issue(
    hass: HomeAssistant, entry: MockConfigEntry, mock_client: MagicMock
) -> None:
    await _setup(hass, entry)
    button = _entity_id(hass, "button", "refresh")
    issue_id = f"parse_failed_{entry.entry_id}"

    mock_client.async_get_lessons.side_effect = ParseError("odd page")
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "button", "press", {"entity_id": button}, blocking=True
        )
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
    # Entities keep their last state, they are not removed.
    assert hass.states.get(_entity_id(hass, "sensor", "next_lesson")) is not None

    mock_client.async_get_lessons.side_effect = None
    await hass.services.async_call(
        "button", "press", {"entity_id": button}, blocking=True
    )
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    mock_client.clear_cache.assert_called()  # the button reads everything again


async def test_diagnostics_redacted(
    hass: HomeAssistant, entry: MockConfigEntry
) -> None:
    await _setup(hass, entry)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    data = diag["entry"]["data"]
    for key in ENTRY_DATA:
        assert data[key] == "**REDACTED**", key
    assert diag["lesson_count"] == 8
    assert "test-password" not in str(diag)
