"""Parser tests on fixtures (invented names and ids)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest
from conftest import FIXTURES
from minridskola import parsers, summaries
from minridskola.errors import ParseError
from minridskola.summaries import DayStatus, WeeklyLesson, with_detail

SCHOOLS_HTML = (
    '<td onclick="SaveLicNr(\'1111-1111-1111\')"><span class="Xe-Fet">'
    "Test Ridskola A</span>, TESTORT A</td>"
    '<td onclick="SaveLicNr(\'1111-1111-1111\')"><span class="Xe-Fet">'
    "Test Ridskola A</span>, TESTORT A</td>"
    '<td onclick="SaveLicNr(\'2222-2222-2222\')"><span class="Xe-Fet">'
    "Test Ridskola B</span>, TESTORT B</td>"
    '<td onclick="OpenEjAnsluten()"><span class="Xe-Fet">'
    "Test Ridskola C</span>, TESTORT C</td>"
    '<td onclick="SaveLicNr(\'3333-3333-3333\')"><span class="Xe-Fet">'
    "Test Ridskola D</span>, TESTORT D</td>"
) + " " * 3000  # a real list page is large; short pages count as redirects


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _weekly() -> WeeklyLesson:
    weekly = parsers.parse_lessons(_read("lekt_start.html"))
    assert len(weekly) == 1
    return weekly[0]


def test_parse_schools() -> None:
    schools = parsers.parse_schools(SCHOOLS_HTML)
    assert [s.school_id for s in schools] == [
        "1111-1111-1111",
        "2222-2222-2222",
        "3333-3333-3333",
    ]
    assert schools[0].name == "Test Ridskola A, Testort A"
    assert all("Ridskola C" not in s.name for s in schools)  # not connected


def test_parse_schools_redirect_page_raises() -> None:
    with pytest.raises(ParseError):
        parsers.parse_schools("<html>Default.aspx</html>")


def test_parse_lessons() -> None:
    w = _weekly()
    assert w.lesson_id == "102B 02"
    assert w.key == "102B" + " " * 11 + "02"
    assert (w.weekday, w.start_time.hour, w.start_time.minute, w.end_time.hour) == (
        0,
        17,
        15,
        18,
    )
    assert w.place == "Lilla ridhuset"
    assert w.instructor == "Test Lärare"
    assert w.horse is None
    assert w.kind == "TEORI"


def test_expand_weekly_dates() -> None:
    now = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)  # Tuesday
    lessons = summaries.expand_weekly([_weekly()], now, weeks=2)
    assert [lesson.start.date().isoformat() for lesson in lessons] == [
        "2026-11-30",
        "2026-12-07",
    ]
    assert lessons[0].end.hour == 18


def test_parse_lesson_detail_limits_period() -> None:
    detail = parsers.parse_lesson_detail(_read("lekt_visa0.html"))
    assert detail.period_start == date(2026, 11, 2)
    assert detail.period_end == date(2027, 1, 11)
    assert detail.message is not None
    assert detail.message.startswith("Kunskapsvecka v 49")
    now = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
    lessons = summaries.expand_weekly([with_detail(_weekly(), detail)], now, weeks=8)
    assert lessons[-1].start.date() == date(2027, 1, 11)  # nothing after period end
    assert lessons[0].note is not None


def test_parse_cancellations() -> None:
    days = dict(
        parsers.parse_cancellations(_read("lekt_visa2.html"), date(2026, 11, 2))
    )
    assert len(days) == 11
    assert days[date(2026, 12, 28)] is DayStatus.CLOSED
    assert days[date(2026, 11, 30)] is DayStatus.THEORY
    assert days[date(2026, 12, 7)] is DayStatus.NORMAL
    assert days[date(2027, 1, 11)] is DayStatus.NORMAL  # year rollover


def test_cancellations_drive_calendar() -> None:
    detail = parsers.parse_lesson_detail(_read("lekt_visa0.html"))
    days = parsers.parse_cancellations(_read("lekt_visa2.html"), date(2026, 11, 2))
    w = replace(with_detail(_weekly(), detail), days=days)
    now = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)
    by_date = {r.start.date(): r for r in summaries.expand_weekly([w], now, weeks=8)}
    assert by_date[date(2026, 11, 30)].kind == "TEORI"
    assert by_date[date(2026, 12, 7)].kind is None
    assert date(2026, 12, 28) not in by_date  # closed day


def test_ticked_checkbox_is_cancelled() -> None:
    # The form of a cancelled date has not been seen on a real page yet.
    html = _read("lekt_visa2.html").replace(
        'name="ctl00$ContentPlaceHolder1$cbS2650"',
        'name="ctl00$ContentPlaceHolder1$cbS2650" checked="checked"',
    )
    days = parsers.parse_cancellations(html, date(2026, 11, 2))
    assert dict(days)[date(2026, 12, 7)] is DayStatus.CANCELLED
    w = replace(_weekly(), days=days)
    res = summaries.expand_weekly([w], datetime(2026, 11, 30, 8, 0, tzinfo=UTC))
    assert next(r for r in res if r.start.date() == date(2026, 12, 7)).cancelled


def test_parse_history() -> None:
    hist = parsers.parse_history(_read("lekt_visa3.html"))
    assert len(hist) == 5
    assert (hist[0].year, hist[0].week, hist[0].horse, hist[0].level) == (
        2026,
        48,
        "Unni",
        "Gul",
    )
    assert hist[3].kind == "TEORI"
    assert hist[3].horse is None


@pytest.mark.parametrize(
    "func",
    [
        parsers.parse_history,
        parsers.parse_lessons,
        parsers.parse_lesson_detail,
    ],
)
def test_wrong_page_raises(func: object) -> None:
    # A wrong page must raise, never return an empty result.
    with pytest.raises(ParseError):
        func("<html>login</html>")  # type: ignore[operator]


def test_cancellations_wrong_page_raises() -> None:
    with pytest.raises(ParseError):
        parsers.parse_cancellations("<html>x</html>", date(2026, 11, 2))


def test_login_result_and_name() -> None:
    html = '<span id="ContentPlaceHolder1_labWelcomeBig">V <b>Test Child A!</b></span>'
    assert parsers.parse_login_result(html)
    assert parsers.parse_welcome_name(html) == "Test Child A"
    assert not parsers.parse_login_result("<html>login</html>")


def test_cancellations_any_attribute_order() -> None:
    html = (
        '<span style="color:Gray;" class="w3-validate F1">'
        '<input checked="checked" type="checkbox" id="ContentPlaceHolder1_cbS2650" />'
        '<label for="ContentPlaceHolder1_cbS2650">&nbsp;07&nbsp;dec&nbsp;</label></span>'
        '<span title="x" class="w3-validate F1 Xe-AvbokningsTextStangd">'
        '<input type="checkbox" id="ContentPlaceHolder1_cbS2653" disabled="disabled" />'
        '<label for="ContentPlaceHolder1_cbS2653">&nbsp;28&nbsp;dec&nbsp;</label></span>'
    )
    days = dict(parsers.parse_cancellations(html, date(2026, 11, 2)))
    assert days == {
        date(2026, 12, 7): DayStatus.CANCELLED,
        date(2026, 12, 28): DayStatus.CLOSED,
    }


def test_cancellations_small_screen_only() -> None:
    html = (
        '<span class="w3-validate F1"><input id="ContentPlaceHolder1_cbL2701" '
        'type="checkbox" /><label for="ContentPlaceHolder1_cbL2701">04 jan</label></span>'
    )
    days = parsers.parse_cancellations(html, date(2026, 11, 2))
    assert days == ((date(2027, 1, 4), DayStatus.NORMAL),)  # after a November start


def test_cancellation_year_from_today_when_period_unknown() -> None:
    html = (FIXTURES / "lekt_visa2.html").read_text(encoding="utf-8")
    with_period = parsers.parse_cancellations(html, date(2026, 11, 2))
    # Without the period the reference is today, here in January.
    from_today = parsers.parse_cancellations(html, date(2027, 1, 5))
    assert from_today == with_period
    assert parsers.parse_cancellations(html, date(2026, 12, 29)) == with_period
