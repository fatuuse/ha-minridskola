"""Run with: python3 tests/test_summaries.py (no Home Assistant needed)."""

import importlib.util
import pathlib
from datetime import UTC, datetime, timedelta

path = (
    pathlib.Path(__file__).parent.parent / "custom_components/minridskola/summaries.py"
)
spec = importlib.util.spec_from_file_location("summaries", path)
mod = importlib.util.module_from_spec(spec)
import sys

sys.modules["summaries"] = mod  # needed for dataclasses
spec.loader.exec_module(mod)

now = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)


def lesson(i, start_h, cancelled=False, dur=1):
    s = now + timedelta(hours=start_h)
    return mod.Lesson(
        str(i), s, s + timedelta(hours=dur), "Test lesson", cancelled=cancelled
    )


lessons = [
    lesson(1, -5),
    lesson(2, 48),
    lesson(3, 24, cancelled=True),
    lesson(4, 3),
    lesson(5, -0.5, dur=1),
]

assert [l.lesson_id for l in mod.upcoming(lessons, now)] == ["5", "4", "2"]
assert mod.next_lesson(lessons, now).lesson_id == "5"  # ongoing counts
assert [l.lesson_id for l in mod.upcoming(lessons, now, days=1)] == ["5", "4"]
assert mod.next_lesson([], now) is None
print("ok")

# next_update_delay
# No upcoming lessons → idle
assert mod.next_update_delay(
    [],
    now,
    idle=timedelta(hours=24),
    active=timedelta(minutes=15),
    lead=timedelta(hours=1),
) == timedelta(hours=24)

# Lesson starts in 2 h → returns time until 1 h before (1 h), capped to idle
L2 = mod.Lesson("x", now + timedelta(hours=2), now + timedelta(hours=3), "T")
d = mod.next_update_delay(
    [L2],
    now,
    idle=timedelta(hours=24),
    active=timedelta(minutes=15),
    lead=timedelta(hours=1),
)
assert d == timedelta(hours=1), d

# Lesson starts in 30 min (< lead 1h) → active window open
L3 = mod.Lesson(
    "y", now + timedelta(minutes=30), now + timedelta(hours=1, minutes=30), "T"
)
d = mod.next_update_delay(
    [L3],
    now,
    idle=timedelta(hours=24),
    active=timedelta(minutes=15),
    lead=timedelta(hours=1),
)
assert d == timedelta(minutes=15), d
print("schedule ok")

# kind (TEORI) only applies to the current week; a message naming a week only to that week
from datetime import time as _time

mon = datetime(2026, 11, 30, 8, 0, tzinfo=UTC)  # ISO week 49
w = mod.WeeklyLesson(
    "a",
    0,
    _time(17, 15),
    _time(18, 15),
    kind="TEORI",
    message="Kunskapsvecka v 49. Under vecka 49 är alla ridlektioner utbytta.",
)
w2 = mod.WeeklyLesson("b", 0, _time(18, 15), _time(19, 15), message="Ta med hjälm")
res = mod.expand_weekly([w, w2], mon, weeks=2)
by_day = {(r.lesson_id.split("_")[0], r.start.date().isoformat()): r for r in res}
assert by_day[("a", "2026-11-30")].title == "Ridlektion (TEORI)"
assert by_day[("a", "2026-11-30")].note is not None
assert by_day[("a", "2026-12-07")].title == "Ridlektion"
assert by_day[("a", "2026-12-07")].note is None
assert by_day[("b", "2026-12-07")].note == "Ta med hjälm"
print("week-scoped kind/message ok")
