"""Config flow tests. Need pytest-homeassistant-custom-component (skipped without it)."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.minridskola.const import (
    CONF_CHILD_ID,
    CONF_CHILD_NAME,
    CONF_DEBUG,
    CONF_PASSWORD,
    CONF_SCHOOL_ID,
    CONF_SCHOOL_NAME,
    CONF_TACK_UP_MINUTES,
    CONF_USERNAME,
    DOMAIN,
)
from custom_components.minridskola.errors import AuthError, ConnectError, ParseError
from custom_components.minridskola.summaries import Child, School

SCHOOL_ID = "1111-1111-1111"
SCHOOL_NAME = "Test Ridskola A, Testort A"
CHILD = Child("abc123", "Test Child A")
CREDENTIALS = {CONF_USERNAME: "000101-0000", CONF_PASSWORD: "test-password"}
ENTRY_DATA = {
    CONF_SCHOOL_ID: SCHOOL_ID,
    CONF_SCHOOL_NAME: SCHOOL_NAME,
    **CREDENTIALS,
    CONF_CHILD_ID: CHILD.child_id,
    CONF_CHILD_NAME: CHILD.name,
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Allow loading the custom integration."""


@pytest.fixture(autouse=True)
def mock_setup_entry() -> Generator[AsyncMock]:
    """Do not set up the integration after the flow (no network)."""
    with patch(
        "custom_components.minridskola.async_setup_entry", return_value=True
    ) as mock:
        yield mock


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """Replace the HTTP client used by the flow."""
    with patch(
        "custom_components.minridskola.config_flow.MinRidskolaClient", autospec=True
    ) as cls:
        client = cls.return_value
        client.async_get_schools.return_value = [School(SCHOOL_ID, SCHOOL_NAME)]
        client.async_get_children.return_value = [CHILD]
        yield client


async def _to_credentials(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SCHOOL_ID: SCHOOL_ID}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "credentials"
    return result["flow_id"]


async def test_full_flow(hass: HomeAssistant, mock_client: MagicMock) -> None:
    flow_id = await _to_credentials(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, CREDENTIALS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"{CHILD.name} ({SCHOOL_NAME})"
    assert result["data"] == ENTRY_DATA
    assert result["result"].unique_id == f"{SCHOOL_ID}_{CHILD.child_id}"
    mock_client.async_logout.assert_awaited()


async def test_manual_school(hass: HomeAssistant, mock_client: MagicMock) -> None:
    mock_client.async_get_schools.side_effect = ConnectError("down")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["step_id"] == "school_manual"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SCHOOL_ID: "123", CONF_SCHOOL_NAME: ""}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_SCHOOL_ID: "invalid_school_id"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SCHOOL_ID: f" {SCHOOL_ID} ", CONF_SCHOOL_NAME: ""}
    )
    assert result["step_id"] == "credentials"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_SCHOOL_ID] == SCHOOL_ID
    assert result["data"][CONF_SCHOOL_NAME] == SCHOOL_ID  # name defaults to the id


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (AuthError("no"), "invalid_auth"),
        (ConnectError("down"), "cannot_connect"),
        (ParseError("odd page"), "parse_error"),
    ],
)
async def test_credentials_errors_recover(
    hass: HomeAssistant, mock_client: MagicMock, error: Exception, key: str
) -> None:
    flow_id = await _to_credentials(hass)
    mock_client.async_get_children.side_effect = error
    result = await hass.config_entries.flow.async_configure(flow_id, CREDENTIALS)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": key}
    mock_client.async_get_children.side_effect = None
    result = await hass.config_entries.flow.async_configure(flow_id, CREDENTIALS)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_no_children(hass: HomeAssistant, mock_client: MagicMock) -> None:
    mock_client.async_get_children.return_value = []
    flow_id = await _to_credentials(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, CREDENTIALS)
    assert result["errors"] == {"base": "no_children"}


async def test_choose_child(hass: HomeAssistant, mock_client: MagicMock) -> None:
    other = Child("def456", "Test Child B")
    mock_client.async_get_children.return_value = [CHILD, other]
    flow_id = await _to_credentials(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, CREDENTIALS)
    assert result["step_id"] == "child"
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_CHILD_ID: other.child_id}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_CHILD_NAME] == other.name


async def test_already_configured(hass: HomeAssistant, mock_client: MagicMock) -> None:
    MockConfigEntry(
        domain=DOMAIN, unique_id=f"{SCHOOL_ID}_{CHILD.child_id}", data=ENTRY_DATA
    ).add_to_hass(hass)
    flow_id = await _to_credentials(hass)
    result = await hass.config_entries.flow.async_configure(flow_id, CREDENTIALS)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=f"{SCHOOL_ID}_{CHILD.child_id}", data=ENTRY_DATA
    )
    entry.add_to_hass(hass)
    return entry


async def test_reauth(hass: HomeAssistant, mock_client: MagicMock) -> None:
    entry = _entry(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    new = {CONF_USERNAME: CREDENTIALS[CONF_USERNAME], CONF_PASSWORD: "new-password"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], new)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_PASSWORD] == "new-password"


async def test_reauth_wrong_account(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    entry = _entry(hass)
    mock_client.async_get_children.return_value = [Child("other", "Test Child B")]
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "wrong_account"}
    assert entry.data[CONF_PASSWORD] == CREDENTIALS[CONF_PASSWORD]


async def test_reauth_invalid_auth(hass: HomeAssistant, mock_client: MagicMock) -> None:
    entry = _entry(hass)
    mock_client.async_get_children.side_effect = AuthError("no")
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], CREDENTIALS
    )
    assert result["errors"] == {"base": "invalid_auth"}


async def test_options_settings(hass: HomeAssistant) -> None:
    entry = _entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "settings"}
    )
    assert result["step_id"] == "settings"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_DEBUG: True, CONF_TACK_UP_MINUTES: 45}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_DEBUG: True, CONF_TACK_UP_MINUTES: 45}
