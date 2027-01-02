"""HTTP client for minridskola."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from collections import deque
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import Final
from urllib.parse import quote, urljoin

import aiohttp

from .const import (
    BASE_URL,
    DEBUG_BUFFER_SIZE,
    LOGIN_FIELD_PASS,
    LOGIN_FIELD_SUBMIT,
    LOGIN_FIELD_USER,
    PATH_CANCELLATIONS,
    PATH_HISTORY,
    PATH_LANDING,
    PATH_LESSON_DETAIL,
    PATH_LESSON_INFO,
    PATH_LESSONS,
    PATH_LOGIN_POST,
    PATH_LOGOUT,
    PATH_SCHOOLS,
    SCHOOLS_BASE_URL,
    SCHOOLS_PLACEHOLDER_LICNR,
)
from .errors import AuthError, ConnectError, ParseError
from .parsers import (
    is_lesson_detail_page,
    parse_autosubmit_form,
    parse_cancellations,
    parse_hidden_fields,
    parse_history,
    parse_lesson_detail,
    parse_lessons,
    parse_login_result,
    parse_schools,
    parse_welcome_name,
)
from .summaries import (
    Child,
    DayStatus,
    HistoryEntry,
    LessonDetail,
    School,
    WeeklyLesson,
    with_detail,
)

_LOGGER = logging.getLogger(__name__)

MAX_HOPS: Final = 4
TIMEOUT: Final = aiohttp.ClientTimeout(total=45)
# Lesson detail, cancellations and attendance history change rarely. They are
# kept until the caller asks for them again (see coordinator for when).


@dataclass
class Capture:
    """One captured response (kept in memory only while debug is on)."""

    method: str
    url: str
    status: int
    elapsed_ms: int
    redirects: list[str]
    body: str


def redact(text: str, secrets: list[str]) -> str:
    """Remove secrets and obvious tokens from text."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, "***")
    return re.sub(
        r"(?i)(password|passwd|pwd)(\"?\s*[:=]\s*\"?)[^\"&\s<]+", r"\1\2***", text
    )


class MinRidskolaClient:
    """Client. Uses its own cookie session (pass aiohttp session with cookie jar)."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        school_id: str | None = None,
        username: str | None = None,
        password: str | None = None,
        debug: bool = False,
    ) -> None:
        self._session = session
        self.school_id = school_id
        self._username = username
        self._password = password
        self.debug = debug
        self.captures: deque[Capture] = deque(maxlen=DEBUG_BUFFER_SIZE)
        self._signed_in = False
        self._detail_cache: dict[str, LessonDetail] = {}
        self._history_cache: tuple[HistoryEntry, ...] | None = None
        self._last_url = BASE_URL + "/"
        self._welcome_name: str | None = None
        # One fetch at a time: the scheduled refresh, the refresh button and a
        # debug dump share one cookie session and sign-in state.
        self._lock = asyncio.Lock()

    @property
    def secrets(self) -> list[str]:
        return [s for s in (self._username, self._password) if s]

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> str:
        url = path if path.startswith("http") else f"{BASE_URL}{path}"
        start = time.monotonic()
        # Log form field NAMES only, never values.
        _LOGGER.debug(
            "%s %s (form fields: %s)",
            method,
            url,
            sorted(data) if data else None,
        )
        try:
            async with self._session.request(
                method,
                url,
                params=params,
                data=data,
                headers=headers,
                timeout=TIMEOUT,
                allow_redirects=True,
            ) as resp:
                body = await resp.text()
                self._last_url = str(resp.url)
                elapsed = int((time.monotonic() - start) * 1000)
                redirects = [str(r.url) for r in resp.history]
                _LOGGER.debug(
                    "<- %s %s status=%s bytes=%s %sms redirects=%s final=%s",
                    method,
                    url,
                    resp.status,
                    len(body),
                    elapsed,
                    len(redirects),
                    resp.url,
                )
                if self.debug:
                    self.captures.append(
                        Capture(
                            method, str(resp.url), resp.status, elapsed, redirects, body
                        )
                    )
                if resp.status in (401, 403):
                    raise AuthError(f"HTTP {resp.status} from {resp.url}")
                if resp.status >= 400:
                    raise ConnectError(f"HTTP {resp.status} from {resp.url}")
                return body
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("Request failed: %s %s: %r", method, url, err)
            raise ConnectError(str(err)) from err

    # --- public API -----------------------------------------------------

    async def async_get_schools(self) -> list[School]:
        # A fresh session (no cookies) works: Init_RidskolorTS.aspx sets the session
        # cookie and redirects to Init_Ridskolor.aspx, which lists the schools.
        # LicNr is only a placeholder; no real school is needed.
        return parse_schools(
            await self._request(
                "GET",
                SCHOOLS_BASE_URL + PATH_SCHOOLS,
                params={"LicNr": SCHOOLS_PLACEHOLDER_LICNR},
            )
        )

    async def async_login(self) -> None:
        if not (self._username and self._password):
            raise AuthError("Missing credentials")
        if not self.school_id:
            raise AuthError("Missing school")
        _LOGGER.debug("[session] Signing in")
        # Landing page -> Default2 -> Default3?LicNr=<school>: two auto-submitted
        # hand-overs that carry the sign-in fields. Default3 redirects to the
        # ASP.NET form at Init_LoggaIn.aspx, which is posted below.
        saved = {
            "SavedLicNr": self.school_id,
            "SavedUserPersNr": self._username,
            "SavedUserPasswd": self._password,
        }
        page = await self._request("GET", PATH_LANDING)
        for _ in range(2):
            page = await self._post_autosubmit(page, saved)
        form = parse_hidden_fields(page)
        form.update(
            {
                LOGIN_FIELD_USER: self._username,
                LOGIN_FIELD_PASS: self._password,
                LOGIN_FIELD_SUBMIT: "Logga in",
            }
        )
        body = await self._request("POST", PATH_LOGIN_POST, data=form)
        # Login passes through auto-submitting pages (Init_LoggaIn_Save -> Main_Init -> Main_Start).
        for _ in range(MAX_HOPS):
            if parse_login_result(body):
                break
            hop = parse_autosubmit_form(body)
            if not hop:
                break
            action, fields = hop
            _LOGGER.debug("Following auto-submit form -> %s", action)
            body = await self._request(
                "POST", urljoin(self._last_url, action), data=fields
            )
        if not parse_login_result(body):
            title = re.search(r"<title>(.*?)</title>", body, re.DOTALL | re.IGNORECASE)
            _LOGGER.debug(
                "Login not accepted: final=%s title=%r bytes=%d",
                self._last_url,
                title.group(1).strip() if title else None,
                len(body),
            )
            if "_Nekad" in self._last_url:
                raise AuthError(
                    "Inloggningen nekades. Kontrollera användarnamn/personnummer och lösenord, "
                    "och att kontot är aktiverat hos ridskolan."
                )
            raise AuthError("Sign-in rejected or unexpected page")
        self._welcome_name = parse_welcome_name(body)
        self._signed_in = True
        _LOGGER.debug("[session] Signed in")

    async def _post_autosubmit(self, page: str, fields: dict[str, str]) -> str:
        hop = parse_autosubmit_form(page)
        if hop is None:
            raise ParseError("Expected an auto-submit form during sign-in")
        action, _hidden = hop
        return await self._request("POST", urljoin(self._last_url, action), data=fields)

    async def _ensure_login(self) -> None:
        if not self._signed_in:
            await self.async_login()

    async def async_get_children(self) -> list[Child]:
        """One account = one child (login uses the child's personal number)."""
        await self._ensure_login()
        if not self._welcome_name:
            # async_login() always sets this (or raises) on success.
            raise AuthError("Missing welcome name after sign-in")
        # Stable id without storing the personal number in unique ids.
        child_id = hashlib.sha256((self._username or "").encode()).hexdigest()[:12]
        return [Child(child_id, self._welcome_name)]

    async def async_logout(self, reason: str = "done") -> None:
        """Sign out (best effort, never raises) so no session lingers on the server."""
        if not self._signed_in:
            _LOGGER.debug("[session] Not signed in, no sign-out needed (%s)", reason)
            return
        self._signed_in = False
        try:
            await self._request("GET", PATH_LOGOUT)
            _LOGGER.debug("[session] Signed out (%s)", reason)
        except (ConnectError, AuthError) as err:
            _LOGGER.debug("[session] Sign-out failed, ignored (%s): %r", reason, err)

    def clear_cache(self) -> None:
        """Forget cached pages so the next fetch reads everything again."""
        _LOGGER.debug("[cache] Cleared")
        self._detail_cache.clear()
        self._history_cache = None

    async def async_get_lessons(
        self,
        keep_session: bool = False,
        refresh_details: bool = False,
        refresh_history: bool = False,
    ) -> list[WeeklyLesson]:
        """Fetch lessons. Signs out afterwards unless keep_session=True.

        Detail/cancellation pages and the history page are read only when asked
        for or not fetched yet; otherwise the cached result is used.
        """
        async with self._lock:
            try:
                return await self._get_lessons(refresh_details, refresh_history)
            finally:
                if not keep_session:
                    await self.async_logout("fetch finished")

    async def _get_lessons(
        self, refresh_details: bool, refresh_history: bool
    ) -> list[WeeklyLesson]:
        reused_session = self._signed_in
        _LOGGER.debug(
            "[fetch] Start (session: %s, refresh details: %s, refresh history: %s)",
            "reused" if reused_session else "new",
            refresh_details,
            refresh_history,
        )
        await self._ensure_login()
        try:
            body = await self._request("GET", PATH_LESSONS)
        except AuthError:
            # Session expired: one re-login, then retry once.
            _LOGGER.debug("[session] Lessons page refused (HTTP 401/403), signing in")
            reused_session = False
            self._signed_in = False
            await self.async_login()
            body = await self._request("GET", PATH_LESSONS)
        try:
            weekly = parse_lessons(body)
        except ParseError:
            if not reused_session:
                raise
            # A kept session may have expired on the server, which then shows
            # the login page instead of an error status. Sign in once more.
            _LOGGER.debug("[session] Kept session not accepted, signing in again")
            self._signed_in = False
            await self.async_login()
            weekly = parse_lessons(await self._request("GET", PATH_LESSONS))
        enriched: list[WeeklyLesson] = []
        detail_opened = False
        for w in weekly:
            cached = self._detail_cache.get(w.key)
            if cached is not None and not refresh_details:
                _LOGGER.debug("[cache] Details for %s from cache", w.lesson_id)
                enriched.append(with_detail(w, cached))
                continue
            _LOGGER.debug(
                "[fetch] Reading details for %s (%s)",
                w.lesson_id,
                "requested" if refresh_details else "not cached",
            )
            detail_url = f"{PATH_LESSON_DETAIL}?KNummerPlats={quote(w.key)}"
            # Selects the lesson in the session, then redirects to whichever tab
            # the account last showed (details, cancellations or history).
            body = await self._request("GET", detail_url)
            detail_opened = True
            other_tab: str | None = None
            if not is_lesson_detail_page(body):
                _LOGGER.debug(
                    "[fetch] %s: site opened another tab, reading the details tab",
                    w.lesson_id,
                )
                other_tab = body
                body = await self._request("GET", PATH_LESSON_INFO)
            complete = True
            try:
                detail = parse_lesson_detail(body)
            except ParseError as err:
                _LOGGER.debug(
                    "[parse] Detail page not parsed for %s: %r", w.lesson_id, err
                )
                # Still read the cancellations so closed days are known; the
                # details are not cached and are tried again next time.
                detail = LessonDetail()
                complete = False
            # Session-bound: shows the lesson selected just before. When the site
            # already redirected to this tab, that page is used instead.
            ref = detail.period_start or datetime.now(UTC).date()
            try:
                days = self._cancellations_from(other_tab, ref)
                if days is None:
                    days = parse_cancellations(
                        await self._request("GET", PATH_CANCELLATIONS), ref
                    )
            except ParseError as err:
                _LOGGER.debug(
                    "[parse] Cancellations not parsed for %s: %r", w.lesson_id, err
                )
                days = ()
            detail = replace(detail, days=days)
            _LOGGER.debug(
                "[parse] %s: period %s - %s, message: %s, dates: %s",
                w.lesson_id,
                detail.period_start,
                detail.period_end,
                "yes" if detail.message else "no",
                ", ".join(f"{d:%m-%d} {st}" for d, st in days if st != "normal")
                or f"{len(days)} normal",
            )
            if complete:
                self._detail_cache[w.key] = detail
            enriched.append(with_detail(w, detail))
        history = await self._get_history(weekly, refresh_history, detail_opened)
        return [replace(w, history=history) for w in enriched]

    @staticmethod
    def _cancellations_from(
        page: str | None, ref: date
    ) -> tuple[tuple[date, DayStatus], ...] | None:
        """Cancellations from a page already fetched, or None if it is another tab."""
        if page is None:
            return None
        try:
            days = parse_cancellations(page, ref)
        except ParseError:
            return None
        _LOGGER.debug("[cache] Cancellations taken from the redirected page")
        return days

    async def _get_history(
        self, weekly: list[WeeklyLesson], refresh: bool, detail_opened: bool
    ) -> tuple[HistoryEntry, ...]:
        """Attendance history is per child, not per lesson, and changes rarely."""
        if self._history_cache is not None and not refresh:
            _LOGGER.debug(
                "[cache] History from cache (%d weeks)", len(self._history_cache)
            )
            return self._history_cache
        _LOGGER.debug(
            "[fetch] Reading history (%s)",
            "requested" if refresh else "not cached",
        )
        if not weekly:
            return ()
        try:
            if not detail_opened:
                # The history page needs a lesson detail page opened in the same
                # session, otherwise the site answers with an error page.
                await self._request(
                    "GET", f"{PATH_LESSON_DETAIL}?KNummerPlats={quote(weekly[0].key)}"
                )
            history = tuple(parse_history(await self._request("GET", PATH_HISTORY)))
        except ParseError as err:
            _LOGGER.debug("[parse] History not parsed: %r", err)
            # Keep showing the last known history rather than none.
            return self._history_cache or ()
        self._history_cache = history
        _LOGGER.debug("[parse] History: %d weeks", len(history))
        return history
