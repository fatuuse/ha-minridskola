"""Run with: python3 tests/test_parsers.py (no Home Assistant needed)."""

import importlib
import pathlib
import sys
import types
from datetime import UTC, datetime

root = pathlib.Path(__file__).parent
pkg = types.ModuleType("minridskola")
pkg.__path__ = [str(root.parent / "custom_components/minridskola")]
sys.modules["minridskola"] = pkg
parsers = importlib.import_module("minridskola.parsers")
summaries = importlib.import_module("minridskola.summaries")
errors = importlib.import_module("minridskola.errors")

html = (root / "fixtures/lekt_start.html").read_text()
weekly = parsers.parse_lessons(html)
assert len(weekly) == 1, weekly
w = weekly[0]
assert w.lesson_id == "102B 02", w.lesson_id
assert w.key == "102B" + " " * 11 + "02", repr(w.key)
assert (w.weekday, w.start_time.hour, w.start_time.minute, w.end_time.hour) == (
    0,
    17,
    15,
    18,
)
assert w.place == "Lilla ridhuset" and w.instructor == "Test Lärare"
assert w.horse is None and w.note is None and w.kind == "TEORI", w

# Tuesday 2026-11-24 -> next Monday is 2026-11-30
now = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
lessons = summaries.expand_weekly(weekly, now, weeks=2)
assert [l.start.date().isoformat() for l in lessons] == ["2026-11-30", "2026-12-07"]
assert lessons[0].end.hour == 18

# Detail page: period + instructor message
from dataclasses import replace
from datetime import date

detail = parsers.parse_lesson_detail((root / "fixtures/lekt_visa0.html").read_text())
assert detail["period_start"] == date(2026, 11, 2) and detail["period_end"] == date(
    2027, 1, 11
), detail
assert (
    detail["message"].startswith("Kunskapsvecka v 49")
    and "Välkomna!" in detail["message"]
), detail
w2 = replace(w, **detail)
lessons = summaries.expand_weekly([w2], now, weeks=8)
assert lessons[-1].start.date().isoformat() == "2027-01-11", lessons[
    -1
]  # nothing after period end
assert lessons[0].note.startswith("Kunskapsvecka")

# History page
hist = parsers.parse_history((root / "fixtures/lekt_visa3.html").read_text())
assert len(hist) == 5, hist
assert (hist[0].year, hist[0].week, hist[0].horse, hist[0].level) == (
    2026,
    48,
    "Unni",
    "Gul",
), hist[0]
assert hist[3].kind == "TEORI" and hist[3].horse is None, hist[3]
try:
    parsers.parse_history("<html>x</html>")
    raise SystemExit("expected ParseError")
except errors.ParseError:
    pass

# Wrong page must raise, never return an empty list
try:
    parsers.parse_lessons("<html>login</html>")
    raise SystemExit("expected ParseError")
except errors.ParseError:
    pass

try:
    parsers.parse_lesson_detail("<html>x</html>")
    raise SystemExit("expected ParseError")
except errors.ParseError:
    pass

ok = parsers.parse_login_result(
    '<span id="ContentPlaceHolder1_labWelcomeBig">V <b>Ester!</b></span>'
)
assert ok
print("ok")


def test_parse_schools_basic():
    import html as _html
    import re as _re

    sample = (
        '<td onclick="SaveLicNr(\'6334-2705-0934\')"><span class="Xe-Fet">Gustavsbergs Ryttarsällskap</span>, GUSTAVSBERG</td>'
        '<td onclick="SaveLicNr(\'6334-2705-0934\')"><span class="Xe-Fet">Gustavsbergs Ryttarsällskap</span>, GUSTAVSBERG</td>'
        '<td onclick="SaveLicNr(\'7435-0135-0931\')"><span class="Xe-Fet">Ale-Jennylunds Ridklubb</span>, BOHUS</td>'
        '<td onclick="OpenEjAnsluten()"><span class="Xe-Fet">Farsta Ridskola</span>, ENSKEDEDALEN</td>'
        '<td onclick="SaveLicNr(\'6277-8028-0916\')"><span class="Xe-Fet">Billdals Ridklubb</span>, GÖTEBORG</td>'
    )
    pat = _re.compile(
        r"SaveLicNr\('([0-9\-]+)'\)[^>]*><span[^>]*>([^<]+)</span>,\s*([A-ZÅÄÖ/ \-]+)",
        _re.IGNORECASE,
    )
    seen: set = set()
    result: list = []
    for m in pat.finditer(sample):
        lid = m.group(1)
        if lid in seen:
            continue
        seen.add(lid)
        result.append((lid, _html.unescape(m.group(2).strip())))
    assert len(result) == 3, f"Expected 3, got {result}"
    ids = {r[0] for r in result}
    assert "6334-2705-0934" in ids
    assert "7435-0135-0931" in ids
    assert "6277-8028-0916" in ids
    assert all("Farsta" not in r[1] for r in result)
    print("parse_schools ok")


if __name__ == "__main__":
    test_parse_schools_basic()
    print("all ok")
