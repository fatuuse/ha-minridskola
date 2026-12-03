"""Data coordinator."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import MinRidskolaClient
from .const import (
    ACTIVE_INTERVAL_MINUTES,
    ACTIVE_LEAD_MINUTES,
    CONF_DEBUG,
    CONF_PASSWORD,
    CONF_SCHOOL_ID,
    CONF_USERNAME,
    DOMAIN,
    IDLE_INTERVAL_HOURS,
)
from .errors import AuthError, ConnectError, ParseError
from .summaries import HistoryEntry, Lesson, expand_weekly, next_update_delay

_LOGGER = logging.getLogger(__name__)

EXPAND_WEEKS: Final = 8
ISSUE_PARSE_FAILED: Final = "parse_failed"

type MinRidskolaConfigEntry = ConfigEntry[MinRidskolaCoordinator]


class MinRidskolaCoordinator(DataUpdateCoordinator[list[Lesson]]):
    """Fetch lessons for one child."""

    config_entry: MinRidskolaConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MinRidskolaConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(hours=IDLE_INTERVAL_HOURS),
        )
        # Own session = own cookie jar per entry.
        self.client = MinRidskolaClient(
            async_create_clientsession(hass),
            school_id=entry.data[CONF_SCHOOL_ID],
            username=entry.data[CONF_USERNAME],
            password=entry.data[CONF_PASSWORD],
            debug=entry.options.get(CONF_DEBUG, False),
        )
        self.history: list[HistoryEntry] = []  # newest first
        self._in_active_window = False

    async def async_force_refresh(self) -> None:
        """Refresh now and read every page again (no cached details)."""
        self.client.clear_cache()
        await self.async_refresh()

    @property
    def _issue_id(self) -> str:
        return f"{ISSUE_PARSE_FAILED}_{self.config_entry.entry_id}"

    async def _async_update_data(self) -> list[Lesson]:
        try:
            weekly = await self.client.async_get_lessons(
                keep_session=self._in_active_window,
                fresh_details=self._in_active_window,
            )
        except AuthError as err:
            await self._async_end_session()
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except ParseError as err:
            await self._async_end_session()
            # The site changed or showed an unexpected page: the user should
            # create a debug dump and report it.
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self._issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_PARSE_FAILED,
                translation_placeholders={"title": self.config_entry.title},
            )
            raise self._failed(err) from err
        except ConnectError as err:
            await self._async_end_session()
            raise self._failed(err) from err
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
        self.history = sorted(
            (h for w in weekly for h in w.history),
            key=lambda h: (h.year, h.week),
            reverse=True,
        )
        now = dt_util.now()
        lessons = expand_weekly(weekly, now, EXPAND_WEEKS)
        _LOGGER.debug(
            "Fetched %s weekly lessons, expanded to %s", len(weekly), len(lessons)
        )
        delay = next_update_delay(
            lessons,
            now,
            idle=timedelta(hours=IDLE_INTERVAL_HOURS),
            active=timedelta(minutes=ACTIVE_INTERVAL_MINUTES),
            lead=timedelta(minutes=ACTIVE_LEAD_MINUTES),
        )
        was_active = self._in_active_window
        self._in_active_window = delay <= timedelta(minutes=ACTIVE_INTERVAL_MINUTES)
        if was_active and not self._in_active_window:
            # The kept session is not needed until the next lesson: sign out now
            # instead of leaving it to expire on the server.
            await self._async_end_session()
        self.update_interval = delay
        _LOGGER.debug(
            "Next update in %s (session kept: %s)", delay, self._in_active_window
        )
        return lessons

    async def _async_end_session(self) -> None:
        """Sign out (best effort) and stop keeping the session open."""
        self._in_active_window = False
        await self.client.async_logout()

    def _failed(self, err: Exception) -> UpdateFailed:
        # Retry sooner than the daily idle interval. Never return [] on failure:
        # empty data would drop entities.
        self.update_interval = timedelta(minutes=ACTIVE_INTERVAL_MINUTES)
        return UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="update_failed",
            translation_placeholders={"error": type(err).__name__},
        )
