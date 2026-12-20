"""Data coordinator."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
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
    AFTER_LESSON_MINUTES,
    CONF_DEBUG,
    CONF_PASSWORD,
    CONF_SCHOOL_ID,
    CONF_USERNAME,
    DOMAIN,
    IDLE_INTERVAL_HOURS,
    LEAD_MINUTES,
    RETRY_MINUTES,
)
from .devices import async_register_parent_device
from .errors import AuthError, ConnectError, ParseError
from .summaries import (
    HistoryEntry,
    Lesson,
    expand_weekly,
    is_details_refresh,
    lesson_ended_since,
    missing_history_weeks,
    next_refresh,
)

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
        # Parent device of the rider's child device (must exist before entities).
        self.parent_device_id = async_register_parent_device(hass, entry)
        self.history: list[HistoryEntry] = []  # newest first
        # When the history page was last read; it only changes after a lesson.
        self._history_read_at: datetime | None = None
        # Weeks of ended lessons not yet in the history (read again until found).
        self._history_missing: set[tuple[int, int]] = set()

    async def async_force_refresh(self) -> None:
        """Refresh now and read every page again (no cached details)."""
        _LOGGER.debug("[schedule] Forced refresh (all pages)")
        self.client.clear_cache()
        self._history_read_at = None
        await self.async_refresh()

    @property
    def _issue_id(self) -> str:
        return f"{ISSUE_PARSE_FAILED}_{self.config_entry.entry_id}"

    async def _async_update_data(self) -> list[Lesson]:
        now = dt_util.now()
        known = self.data or []
        # Details (period, instructor message, cancellations) are read at the
        # first refresh before a lesson; history at the last one after it.
        refresh_details = is_details_refresh(known, now, LEAD_MINUTES)
        refresh_history = lesson_ended_since(
            known, self._history_read_at, now, AFTER_LESSON_MINUTES
        ) or bool(self._history_missing)
        _LOGGER.debug(
            "[schedule] Update at %s (details: %s, history: %s, known lessons: %d, "
            "weeks missing in history: %s)",
            now.strftime("%Y-%m-%d %H:%M:%S"),
            refresh_details,
            refresh_history,
            len(known),
            sorted(self._history_missing) or "none",
        )
        try:
            # Refreshes are far apart, so the client signs out after each one.
            weekly = await self.client.async_get_lessons(
                refresh_details=refresh_details,
                refresh_history=refresh_history,
            )
        except AuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except ParseError as err:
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
            raise self._failed(err) from err
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
        if refresh_history or self._history_read_at is None:
            self._history_read_at = now
        self.history = sorted(
            (h for w in weekly for h in w.history),
            key=lambda h: (h.year, h.week),
            reverse=True,
        )
        lessons = expand_weekly(weekly, now, EXPAND_WEEKS)
        # Recently ended lessons whose week the site has not registered yet.
        self._history_missing = missing_history_weeks(
            [*known, *lessons], self.history, now
        )
        if self._history_missing:
            _LOGGER.debug(
                "[schedule] Weeks not yet in history, read again next time: %s",
                sorted(self._history_missing),
            )
        delay, purpose = next_refresh(
            lessons,
            dt_util.now(),
            idle=timedelta(hours=IDLE_INTERVAL_HOURS),
            lead=LEAD_MINUTES,
            after=AFTER_LESSON_MINUTES,
        )
        self.update_interval = delay
        _LOGGER.debug(
            "[schedule] Fetched %s weekly lessons, expanded to %s. "
            "Next update in %s at %s (%s)",
            len(weekly),
            len(lessons),
            delay,
            (dt_util.now() + delay).strftime("%Y-%m-%d %H:%M"),
            purpose,
        )
        return lessons

    def _failed(self, err: Exception) -> UpdateFailed:
        # Retry sooner than the daily idle interval. Never return [] on failure:
        # empty data would drop entities.
        self.update_interval = timedelta(minutes=RETRY_MINUTES)
        _LOGGER.debug(
            "[schedule] Update failed (%s), retry in %s min",
            type(err).__name__,
            RETRY_MINUTES,
        )
        return UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="update_failed",
            translation_placeholders={"error": type(err).__name__},
        )
