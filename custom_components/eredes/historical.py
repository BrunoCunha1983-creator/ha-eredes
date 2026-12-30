"""Idempotent, dated E-REDES external statistics; no EasyHAN writes."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.components.recorder import get_instance  # type: ignore[attr-defined]
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.const import UnitOfEnergy
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .periods import INTERVAL, unique_intervals, yesterday_window

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .coordinator import ERedesCoordinator
    from .eredes_api.models import ConsumptionReading

_LOGGER = logging.getLogger(__name__)
MAX_DAYS_PER_REQUEST = 31
TOTAL_HISTORY_DAYS = 365


async def async_import_historical_data(
    hass: HomeAssistant,
    coordinator: ERedesCoordinator,
) -> None:
    """Append full hours after the last stored hour, preserving the sum baseline.

    On a gap, stop and retry from that hour on the next import. Never fill gaps
    with zero or shift historical consumption to the current date. Revisions to
    already imported hours need a separate, explicit historical rebuild.
    """
    if coordinator.config_entry.options.get("energy_source", "eredes") != "eredes":
        return
    if "recorder" not in hass.config.components:
        _LOGGER.warning("Historical import requires recorder")
        return
    statistic_id = coordinator.statistic_id
    last_stats = await get_instance(hass).async_add_executor_job(
        get_last_statistics,
        hass,
        1,
        statistic_id,
        True,
        {"sum"},
    )
    _, end = yesterday_window(dt_util.utcnow(), coordinator.timezone)
    start = end - timedelta(days=TOTAL_HISTORY_DAYS)
    initial_sum = 0.0
    has_history = bool(last_stats and statistic_id in last_stats)
    if has_history:
        last = last_stats[statistic_id][0]
        start = datetime.fromtimestamp(last["start"], UTC) + timedelta(hours=1)
        if last["sum"] is None:
            _LOGGER.error("Missing cumulative sum in existing E-REDES statistics")
            return
        initial_sum = float(last["sum"])
    if start >= end:
        return

    all_readings: list[ConsumptionReading] = []
    cursor = start
    while cursor < end:
        stop = min(cursor + timedelta(days=MAX_DAYS_PER_REQUEST), end)
        # Fail on network/auth/parsing errors; never jump over a failed chunk.
        consumption = await coordinator.client.get_consumption(
            coordinator.cpe,
            cursor.astimezone(coordinator.timezone),
            stop.astimezone(coordinator.timezone),
        )
        all_readings.extend(consumption.readings)
        cursor = stop
    statistics = _aggregate_to_hourly_statistics(
        all_readings,
        start,
        end,
        coordinator.interval_convention,
        initial_sum=initial_sum,
        require_start=has_history,
    )
    if not statistics:
        return
    metadata = StatisticMetaData(
        has_mean=False,
        has_sum=True,
        mean_type=StatisticMeanType.NONE,
        name=f"E-REDES Energy ({coordinator.cpe[-8:]})",
        source=DOMAIN,
        statistic_id=statistic_id,
        unit_class="energy",
        unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
    )
    async_add_external_statistics(hass, metadata, statistics)
    _LOGGER.info("Queued %d historical hours for E-REDES", len(statistics))


def _aggregate_to_hourly_statistics(
    readings: list[ConsumptionReading],
    start: datetime,
    end: datetime,
    convention: str = "end",
    *,
    initial_sum: float = 0.0,
    require_start: bool = False,
) -> list[StatisticData]:
    """Aggregate a continuous sequence of complete UTC hours exactly once."""
    intervals = unique_intervals(readings, start, end, convention)
    if not intervals:
        return []
    cursor = start.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    if not require_start:
        cursor = min(intervals).replace(minute=0, second=0, microsecond=0)
    statistics: list[StatisticData] = []
    total = initial_sum
    while cursor + timedelta(hours=1) <= end.astimezone(UTC):
        stamps = [cursor + INTERVAL * index for index in range(4)]
        if not all(stamp in intervals for stamp in stamps):
            if not require_start and not statistics:
                cursor += timedelta(hours=1)
                continue
            _LOGGER.warning("Historical gap at %s; import will retry this hour", cursor)
            break
        value = sum(intervals[stamp].value_kwh for stamp in stamps)
        total += value
        statistics.append(StatisticData(start=cursor, state=value, sum=total))
        cursor += timedelta(hours=1)
    return statistics
