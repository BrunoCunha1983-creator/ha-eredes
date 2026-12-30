"""Pure helpers for explicitly dated, quarter-hour energy readings."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from math import isfinite
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from zoneinfo import ZoneInfo

    from .eredes_api.models import ConsumptionReading

INTERVAL = timedelta(minutes=15)


def yesterday_window(now: datetime, timezone: ZoneInfo) -> tuple[datetime, datetime]:
    """Return local calendar-day bounds, including 23/25-hour DST days."""
    end = now.astimezone(timezone).replace(hour=0, minute=0, second=0, microsecond=0)
    return end - timedelta(days=1), end


def interval_start(reading: ConsumptionReading, convention: str) -> datetime:
    """API Z/offset timestamps are instants; legacy naive timestamps mean UTC."""
    stamp = reading.timestamp
    stamp = stamp.replace(tzinfo=UTC) if stamp.tzinfo is None else stamp.astimezone(UTC)
    return stamp - INTERVAL if convention == "end" else stamp


def unique_intervals(
    readings: list[ConsumptionReading],
    start: datetime,
    end: datetime,
    convention: str = "end",
) -> dict[datetime, ConsumptionReading]:
    """Select complete intervals in [start, end), deduplicated and ordered in UTC.

    Conflicting duplicates are excluded rather than arbitrarily counted. Off-grid,
    negative and non-finite consumption are not valid import energy readings.
    """
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    result: dict[datetime, ConsumptionReading] = {}
    conflicts: set[datetime] = set()
    for reading in readings:
        stamp = interval_start(reading, convention)
        if (
            not isfinite(reading.value_wh)
            or reading.value_wh < 0
            or stamp.minute % 15
            or stamp.second
            or stamp.microsecond
            or stamp < start
            or stamp + INTERVAL > end
            or stamp in conflicts
        ):
            continue
        if stamp in result and result[stamp].value_wh != reading.value_wh:
            conflicts.add(stamp)
            del result[stamp]
        else:
            result[stamp] = reading
    return dict(sorted(result.items()))
