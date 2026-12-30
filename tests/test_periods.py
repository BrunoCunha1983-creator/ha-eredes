"""Energy periods: boundaries, UTC offsets, invalid data and DST."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.eredes.eredes_api.models import ConsumptionReading
from custom_components.eredes.periods import (
    INTERVAL,
    unique_intervals,
    yesterday_window,
)

TZ = ZoneInfo("Europe/Lisbon")


@pytest.mark.parametrize(
    ("today", "expected"),
    [
        (datetime(2026, 12, 30, 12, tzinfo=UTC), 96),
        (datetime(2026, 3, 30, 12, tzinfo=UTC), 92),
        (datetime(2026, 10, 26, 12, tzinfo=UTC), 100),
    ],
)
def test_day_length(today, expected):
    start, end = yesterday_window(today, TZ)
    assert (end.astimezone(UTC) - start.astimezone(UTC)) / INTERVAL == expected


def test_midnight_and_duplicates():
    start, end = yesterday_window(datetime(2026, 12, 30, 12, tzinfo=UTC), TZ)
    readings = [
        ConsumptionReading(stamp, 100)
        for stamp in [
            start,
            start + INTERVAL,
            end,
            end + INTERVAL,
            start + INTERVAL,
        ]
    ]
    result = unique_intervals(readings, start, end)
    assert len(result) == 2
    assert list(result) == [start, end - INTERVAL]
    assert sum(r.value_wh for r in result.values()) == 200
    assert len(unique_intervals(readings, start, end, "start")) == 2


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -1])
def test_invalid_energy(value):
    start = datetime(2026, 12, 29, tzinfo=UTC)
    assert not unique_intervals(
        [ConsumptionReading(start + INTERVAL, value)], start, start + timedelta(days=1)
    )


def test_conflicting_duplicates_are_not_counted():
    start = datetime(2026, 12, 29, tzinfo=UTC)
    readings = [ConsumptionReading(start + INTERVAL, x) for x in [100, 200, 100]]
    assert not unique_intervals(readings, start, start + timedelta(days=1))


def test_dst_repeated_hour_remains_two_instants():
    start, end = yesterday_window(datetime(2026, 10, 26, 12, tzinfo=UTC), TZ)
    readings = [
        ConsumptionReading(datetime.fromisoformat(x), 100)
        for x in [
            "2026-10-25T01:15:00+01:00",
            "2026-10-25T01:15:00+00:00",
        ]
    ]
    assert len(unique_intervals(readings, start, end)) == 2
