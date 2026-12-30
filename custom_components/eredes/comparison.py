"""Read-only comparison with a daily BC EasyHAN utility meter."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite
from typing import TYPE_CHECKING, Any

from .periods import yesterday_window

if TYPE_CHECKING:
    from collections.abc import Mapping
    from zoneinfo import ZoneInfo

    from .coordinator import ERedesCoordinatorData


@dataclass
class Comparison:
    """Comparison outputs; no cumulative counter or energy statistics."""

    status: str
    easyhan_kwh: float | None = None
    difference_kwh: float | None = None
    difference_percent: float | None = None


def _timestamp(value: Any) -> datetime | None:
    try:
        stamp = (
            value if isinstance(value, datetime) else datetime.fromisoformat(str(value))
        )
        return stamp if stamp.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def compare_daily(  # noqa: PLR0911, PLR0917 - explicit validation states
    data: ERedesCoordinatorData | None,
    state: str | None,
    attributes: Mapping[str, Any],
    options: Mapping[str, Any],
    now: datetime,
    timezone: ZoneInfo,
) -> Comparison:
    """Compare only matching full days; never compare today against yesterday.

    Source must be a daily utility_meter with midnight reset. Require both reset
    bounds, rejecting monthly/hourly/offset meters and stale restored periods.
    """
    if not options.get("easyhan_enabled", False):
        return Comparison("disabled")
    if state in (None, "unknown", "unavailable"):
        return Comparison("easyhan_unavailable")
    if attributes.get("status") != "collecting" or attributes.get("tariff") is not None:
        return Comparison("invalid_meter")
    start, end = yesterday_window(now, timezone)
    if data is None or data.period_start != start or data.period_end != end:
        return Comparison("eredes_stale")
    last_reset = _timestamp(attributes.get("last_reset"))
    next_reset = _timestamp(attributes.get("next_reset"))
    tomorrow = end + timedelta(days=1)
    if (
        last_reset is None
        or next_reset is None
        or abs((last_reset.astimezone(UTC) - end.astimezone(UTC)).total_seconds()) > 60
        or abs((next_reset.astimezone(UTC) - tomorrow.astimezone(UTC)).total_seconds())
        > 60
    ):
        return Comparison("period_mismatch")
    factor = {"Wh": 0.001, "kWh": 1.0, "MWh": 1000.0}.get(
        str(attributes.get("unit_of_measurement", ""))
    )
    if factor is None:
        return Comparison("invalid_unit")
    try:
        value = float(attributes["last_period"]) * factor
    except (ValueError, TypeError, KeyError):
        return Comparison("invalid_value")
    if not isfinite(value) or value < 0:
        return Comparison("invalid_value")
    if not data.complete or data.yesterday_kwh is None:
        return Comparison("eredes_incomplete", easyhan_kwh=value)
    difference = value - data.yesterday_kwh
    percent = difference / data.yesterday_kwh * 100 if data.yesterday_kwh else None
    exceeds = abs(difference) > options.get("tolerance_kwh", 0.5) and (
        percent is None or abs(percent) > options.get("tolerance_percent", 5.0)
    )
    return Comparison("divergence" if exceeds else "ok", value, difference, percent)
