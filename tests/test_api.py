"""API client tests with a fake HTTP session (no network)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from types import TracebackType
from typing import Self

import pytest
from conftest import FIXTURES
from minridskola.api import MinRidskolaClient
from minridskola.errors import AuthError, ParseError

USERNAME = "000101-0000"  # invented
PASSWORD = "secret-test-password"  # invented

LOGIN_PAGE = (
    '<form action="./Init_LoggaIn.aspx">'
    '<input type="hidden" name="__VIEWSTATE" value="vs" />'
    '<input type="hidden" name="__EVENTVALIDATION" value="ev" /></form>'
)
START_PAGE = (
    '<span id="ContentPlaceHolder1_labWelcomeBig">Välkommen <b>Test Child A!</b></span>'
)
# Landing page and hand-over as captured 2027-01-02 (no ViewState on these).
LANDING_PAGE = (
    '<form name="Default" method="post" action="Default2.aspx?LicNr=">'
    '<input type="hidden" name="SavedLicNr" />'
    '<input type="hidden" name="SavedUserPersNr" />'
    '<input type="hidden" name="SavedUserPasswd" />'
    "<script>document.Default.submit()</script></form>"
)
HANDOVER_PAGE = (
    '<form name="Default" method="post" action="Default3.aspx?LicNr=1111-1111-1111">'
    '<input type="hidden" name="SavedLicNr" />'
    "<script>document.Default.submit()</script></form>"
)
SCHOOLS_PAGE = (
    '<td onclick="SaveLicNr(\'1111-1111-1111\')"><span class="Xe-Fet">'
    "Test Ridskola A</span>, TESTORT A</td>" + " " * 3000
)


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@dataclass
class FakeResponse:
    """Minimal stand-in for aiohttp's response."""

    status: int
    body: str
    url: str
    history: list[FakeResponse] = field(default_factory=list)

    async def text(self) -> str:
        await asyncio.sleep(0)  # yield like real I/O, so fetches can interleave
        return self.body

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        return None


Route = Callable[[str, dict[str, str] | None], tuple[int, str]]


class FakeSession:
    """Serves pages by path and records every request."""

    def __init__(self, routes: dict[str, Route]) -> None:
        self.routes = routes
        self.calls: list[tuple[str, str, dict[str, str] | None]] = []

    def request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
        **_kwargs: object,
    ) -> FakeResponse:
        path = "/" + url.split("://", 1)[1].split("/", 1)[1].split("?", 1)[0]
        self.calls.append((method, path, params or data))
        status, body = self.routes[path](method, data)
        return FakeResponse(status, body, url)

    def paths(self) -> list[str]:
        return [p for _, p, _ in self.calls]


def _page(body: str, status: int = 200) -> Route:
    return lambda _m, _d: (status, body)


def _routes(overrides: dict[str, Route] | None = None) -> dict[str, Route]:
    routes: dict[str, Route] = {
        "/Default.aspx": _page(LANDING_PAGE),
        "/Default2.aspx": _page(HANDOVER_PAGE),
        "/Default3.aspx": _page(LOGIN_PAGE),
        "/Init_LoggaIn.aspx": _page(START_PAGE),
        "/Exit_Utloggning.aspx": _page("<html>bye</html>"),
        "/XenoWebb/Lektioner/Lekt_Start.aspx": _page(_fixture("lekt_start.html")),
        "/XenoWebb/Lektioner/Lekt_VisaLektion0.aspx": _page(
            _fixture("lekt_visa0.html")
        ),
        "/XenoWebb/Lektioner/Lekt_VisaLektion2.aspx": _page(
            _fixture("lekt_visa2.html")
        ),
        "/XenoWebb/Lektioner/Lekt_VisaLektion3.aspx": _page(
            _fixture("lekt_visa3.html")
        ),
        "/Init_RidskolorTS.aspx": _page(SCHOOLS_PAGE),
    }
    routes.update(overrides or {})
    return routes


def _client(session: FakeSession) -> MinRidskolaClient:
    return MinRidskolaClient(
        session,  # type: ignore[arg-type]
        school_id="1111-1111-1111",
        username=USERNAME,
        password=PASSWORD,
    )


async def test_get_schools_uses_placeholder() -> None:
    session = FakeSession(_routes())
    schools = await _client(session).async_get_schools()
    assert [s.school_id for s in schools] == ["1111-1111-1111"]
    assert session.calls == [
        ("GET", "/Init_RidskolorTS.aspx", {"LicNr": "0000-0000-0000"})
    ]


async def test_get_lessons_full_flow(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    session = FakeSession(_routes())
    weekly = await _client(session).async_get_lessons()
    assert len(weekly) == 1
    lesson = weekly[0]
    assert lesson.period_end is not None
    assert lesson.days  # cancellations page parsed
    assert lesson.history  # history page parsed
    paths = session.paths()
    # The cancellations and history pages are session-bound: a detail page first.
    assert paths.index("/XenoWebb/Lektioner/Lekt_VisaLektion0.aspx") < paths.index(
        "/XenoWebb/Lektioner/Lekt_VisaLektion2.aspx"
    )
    assert paths[-1] == "/Exit_Utloggning.aspx"  # signed out afterwards
    assert PASSWORD not in caplog.text
    assert USERNAME not in caplog.text


LESSONS = "/XenoWebb/Lektioner/Lekt_Start.aspx"
DETAIL = "/XenoWebb/Lektioner/Lekt_VisaLektion0.aspx"
CANCELLATIONS = "/XenoWebb/Lektioner/Lekt_VisaLektion2.aspx"
HISTORY = "/XenoWebb/Lektioner/Lekt_VisaLektion3.aspx"


async def test_second_fetch_reads_only_lessons_page() -> None:
    session = FakeSession(_routes())
    client = _client(session)
    await client.async_get_lessons()
    session.calls.clear()
    weekly = await client.async_get_lessons()  # details and history cached
    paths = session.paths()
    assert LESSONS in paths
    assert DETAIL not in paths
    assert CANCELLATIONS not in paths
    assert HISTORY not in paths
    assert weekly[0].days  # cached cancellations kept
    assert weekly[0].history  # cached history kept


async def test_refresh_history_opens_detail_page_first() -> None:
    session = FakeSession(_routes())
    client = _client(session)
    await client.async_get_lessons()
    session.calls.clear()
    await client.async_get_lessons(refresh_history=True)
    paths = session.paths()
    assert paths.index(DETAIL) < paths.index(HISTORY)
    assert CANCELLATIONS not in paths  # details still cached


async def test_refresh_details_and_clear_cache() -> None:
    session = FakeSession(_routes())
    client = _client(session)
    await client.async_get_lessons()
    session.calls.clear()
    await client.async_get_lessons(refresh_details=True)
    paths = session.paths()
    assert CANCELLATIONS in paths
    assert HISTORY not in paths  # history only when asked for
    client.clear_cache()
    session.calls.clear()
    await client.async_get_lessons()
    assert HISTORY in session.paths()


async def test_sign_in_follows_landing_and_hand_overs() -> None:
    session = FakeSession(_routes())
    await _client(session).async_get_lessons()
    paths = session.paths()
    assert paths[:4] == [
        "/Default.aspx",
        "/Default2.aspx",
        "/Default3.aspx",
        "/Init_LoggaIn.aspx",
    ]
    # The sign-in fields are sent on each hand-over, with the school and login.
    _, _, data = session.calls[1]
    assert data == {
        "SavedLicNr": "1111-1111-1111",
        "SavedUserPersNr": USERNAME,
        "SavedUserPasswd": PASSWORD,
    }


async def test_sign_in_without_landing_form_raises_parse_error() -> None:
    routes = _routes({"/Default.aspx": _page("<html>underhåll</html>")})
    with pytest.raises(ParseError):
        await _client(FakeSession(routes)).async_get_lessons()


async def test_rejected_login_raises_auth_error() -> None:
    session = FakeSession(_routes({"/Init_LoggaIn.aspx": _page("<html>fel</html>")}))
    with pytest.raises(AuthError):
        await _client(session).async_get_lessons()


async def test_expired_session_signs_in_again() -> None:
    state = {"lessons": 0}

    def lessons(_m: str, _d: dict[str, str] | None) -> tuple[int, str]:
        state["lessons"] += 1
        if state["lessons"] == 1:
            return 403, "expired"
        return 200, _fixture("lekt_start.html")

    routes = _routes()
    routes["/XenoWebb/Lektioner/Lekt_Start.aspx"] = lessons
    session = FakeSession(routes)
    weekly = await _client(session).async_get_lessons()
    assert len(weekly) == 1
    assert session.paths().count("/Init_LoggaIn.aspx") == 2


async def test_unexpected_lessons_page_raises_parse_error() -> None:
    routes = _routes()
    routes["/XenoWebb/Lektioner/Lekt_Start.aspx"] = _page("<html>?</html>")
    with pytest.raises(ParseError):
        await _client(FakeSession(routes)).async_get_lessons()


async def test_children_use_hashed_id() -> None:
    children = await _client(FakeSession(_routes())).async_get_children()
    assert len(children) == 1
    assert children[0].name == "Test Child A"
    assert USERNAME not in children[0].child_id


async def test_expired_kept_session_signs_in_again() -> None:
    # The server shows the login page (status 200) for an expired session.
    session = FakeSession(_routes())
    client = _client(session)
    await client.async_get_lessons(keep_session=True)
    routes = session.routes
    real = routes[LESSONS]
    state = {"first": True}

    def lessons(method: str, data: dict[str, str] | None) -> tuple[int, str]:
        if state["first"]:
            state["first"] = False
            return 200, LOGIN_PAGE
        return real(method, data)

    routes[LESSONS] = lessons
    session.calls.clear()
    weekly = await client.async_get_lessons()
    assert len(weekly) == 1
    assert session.paths().count("/Init_LoggaIn.aspx") == 1


async def test_fresh_login_with_wrong_page_still_raises() -> None:
    routes = _routes()
    routes[LESSONS] = _page(LOGIN_PAGE)
    session = FakeSession(routes)
    with pytest.raises(ParseError):
        await _client(session).async_get_lessons()
    assert session.paths().count("/Init_LoggaIn.aspx") == 1  # no retry loop


INFO = "/XenoWebb/Lektioner/Lekt_VisaLektion1.aspx"


async def test_detail_redirect_to_other_tab_reads_details_tab() -> None:
    # The site redirects to the tab the account last showed, here cancellations.
    session = FakeSession(
        _routes(
            {
                DETAIL: _page(_fixture("lekt_visa2.html")),
                INFO: _page(_fixture("lekt_visa0.html")),
            }
        )
    )
    client = _client(session)
    weekly = await client.async_get_lessons()
    paths = session.paths()
    assert paths.index(DETAIL) < paths.index(INFO)
    assert weekly[0].period_end is not None  # details parsed from the details tab
    assert weekly[0].days  # cancellations parsed from the redirected page
    assert CANCELLATIONS not in paths  # not fetched a second time
    assert paths.count(DETAIL) == 1  # history reuses the selected lesson
    session.calls.clear()
    await client.async_get_lessons()
    assert INFO not in session.paths()  # details cached


async def test_details_missing_still_reads_cancellations() -> None:
    other = _fixture("lekt_visa2.html")
    session = FakeSession(_routes({DETAIL: _page(other), INFO: _page(other)}))
    client = _client(session)
    weekly = await client.async_get_lessons()
    assert weekly[0].period_end is None
    assert weekly[0].days  # closed days known even without the details
    session.calls.clear()
    await client.async_get_lessons()
    assert INFO in session.paths()  # not cached, tried again


async def test_redirect_to_history_tab_still_reads_cancellations() -> None:
    session = FakeSession(
        _routes(
            {
                DETAIL: _page(_fixture("lekt_visa3.html")),
                INFO: _page(_fixture("lekt_visa0.html")),
            }
        )
    )
    weekly = await _client(session).async_get_lessons()
    assert CANCELLATIONS in session.paths()
    assert weekly[0].days


async def test_fetches_run_one_at_a_time() -> None:
    session = FakeSession(_routes())
    client = _client(session)
    await asyncio.gather(client.async_get_lessons(), client.async_get_lessons())
    paths = session.paths()
    # Each fetch signs in, reads and signs out before the next one starts.
    logins = [i for i, p in enumerate(paths) if p == "/Init_LoggaIn.aspx"]
    assert len(logins) == 2
    assert logins[1] > paths.index("/Exit_Utloggning.aspx")
