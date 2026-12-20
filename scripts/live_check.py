"""Live check of the public minridskola.se pages the integration depends on.

No sign-in and no secrets. Checks that:
1. the school list can be fetched and parsed (the config flow's first step),
2. a school's sign-in page still has the form fields the integration posts,
3. a protected page without a session does not show lessons (redirects away).

Uses the integration's own parsers, so a changed page fails here first.
Exit code 0 = all checks passed, 1 = at least one failed.
"""

from __future__ import annotations

import asyncio
import importlib
import sys
import types
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
_pkg = types.ModuleType("minridskola")
_pkg.__path__ = [str(ROOT / "custom_components" / "minridskola")]
sys.modules["minridskola"] = _pkg
const = importlib.import_module("minridskola.const")
parsers = importlib.import_module("minridskola.parsers")
errors = importlib.import_module("minridskola.errors")

TIMEOUT = aiohttp.ClientTimeout(total=60)
HEADERS = {"User-Agent": "ha-minridskola live check (GitHub Actions)"}


async def _get(
    session: aiohttp.ClientSession, url: str, params: dict[str, str] | None = None
) -> tuple[int, str, str]:
    async with session.get(url, params=params, allow_redirects=True) as resp:
        return resp.status, str(resp.url), await resp.text()


async def check_schools(session: aiohttp.ClientSession) -> str:
    """Return a school id from the list (not printed)."""
    status, _url, body = await _get(
        session,
        const.SCHOOLS_BASE_URL + const.PATH_SCHOOLS,
        {"LicNr": const.SCHOOLS_PLACEHOLDER_LICNR},
    )
    assert status == 200, f"school list: HTTP {status}"
    schools = parsers.parse_schools(body)
    assert schools, "school list: no schools parsed"
    print(f"OK  school list: {len(schools)} connected schools")
    return schools[0].school_id


async def check_login_page(session: aiohttp.ClientSession, school_id: str) -> None:
    status, url, body = await _get(
        session, const.BASE_URL + const.PATH_LOGIN_PAGE, {"LicNr": school_id}
    )
    assert status == 200, f"sign-in page: HTTP {status}"
    hidden = parsers.parse_hidden_fields(body)
    for field in ("__VIEWSTATE", "__EVENTVALIDATION"):
        assert field in hidden, f"sign-in page: hidden field {field} missing"
    for field in (
        const.LOGIN_FIELD_USER,
        const.LOGIN_FIELD_PASS,
        const.LOGIN_FIELD_SUBMIT,
    ):
        assert f'name="{field}"' in body, f"sign-in page: field {field} missing"
    assert not parsers.parse_login_result(body), "sign-in page: looks signed in"
    print(f"OK  sign-in page: form fields present ({url.split('?')[0]})")


async def check_protected_page(session: aiohttp.ClientSession) -> None:
    status, url, body = await _get(session, const.BASE_URL + const.PATH_LESSONS)
    try:
        parsers.parse_lessons(body)
    except errors.ParseError:
        print(f"OK  lessons page without session: no lessons (HTTP {status}, {url})")
        return
    raise AssertionError("lessons page without session: lessons shown")


async def main() -> int:
    failures = 0
    async with aiohttp.ClientSession(timeout=TIMEOUT, headers=HEADERS) as session:
        school_id: str | None = None
        try:
            school_id = await check_schools(session)
        except (AssertionError, errors.ParseError, aiohttp.ClientError) as err:
            failures += 1
            print(f"FAIL {err}")
    # Fresh session (no cookies) for the sign-in and protected pages.
    async with aiohttp.ClientSession(timeout=TIMEOUT, headers=HEADERS) as session:
        checks = [check_protected_page(session)]
        if school_id:
            checks.insert(0, check_login_page(session, school_id))
        for check in checks:
            try:
                await check
            except (AssertionError, errors.ParseError, aiohttp.ClientError) as err:
                failures += 1
                print(f"FAIL {err}")
    print("All checks passed." if not failures else f"{failures} check(s) failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
