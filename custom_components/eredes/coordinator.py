"""Fetch explicitly dated E-REDES historical data, never live power."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_CPE, CONF_SESSION_COOKIE, DEFAULT_SCAN_INTERVAL, DOMAIN
from .eredes_api import (
    ConsumptionData,
    ERedesAuthenticationError,
    ERedesClient,
    ERedesConnectionError,
    ERedesError,
)
from .periods import INTERVAL, unique_intervals, yesterday_window

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .eredes_api.models import ConsumptionReading

_LOGGER = logging.getLogger(__name__)


@dataclass
class ERedesCoordinatorData:
    """Historical values and their actual reference period."""

    consumption: ConsumptionData
    yesterday_kwh: float | None
    last_interval_average_power_w: float | None
    last_reading: ConsumptionReading | None
    last_update: datetime
    period_start: datetime
    period_end: datetime
    expected_intervals: int
    complete: bool


class ERedesCoordinator(DataUpdateCoordinator[ERedesCoordinatorData]):
    """Coordinator for fetching E-REDES data."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=DEFAULT_SCAN_INTERVAL),
        )
        self.config_entry = entry
        self._cpe: str = entry.data[CONF_CPE]
        self.timezone = ZoneInfo(entry.options.get("meter_timezone", "Europe/Lisbon"))
        self.interval_convention = entry.options.get("interval_timestamp", "end")
        self._client = ERedesClient(
            async_get_clientsession(hass), str(entry.data[CONF_SESSION_COOKIE])
        )

    @property
    def cpe(self) -> str:
        """Return the CPE code."""
        return self._cpe

    @property
    def statistic_id(self) -> str:
        """A separate external-statistics namespace, never a sensor entity ID."""
        return f"{DOMAIN}:{self.cpe.lower()}_energy"

    @property
    def client(self) -> ERedesClient:
        """Return the API client."""
        return self._client

    def update_session_cookie(self, session_cookie: str) -> None:
        """Update the session cookie in the client."""
        self._client.update_session_cookie(session_cookie)

    async def _async_update_data(self) -> ERedesCoordinatorData:
        """Fetch yesterday, keeping missing data distinct from measured zero."""
        try:
            now = dt_util.utcnow()
            start, end = yesterday_window(now, self.timezone)
            raw = await self._client.get_consumption(self.cpe, start, end)
            intervals = unique_intervals(
                raw.readings, start, end, self.interval_convention
            )
            readings = list(intervals.values())
            consumption = ConsumptionData(self.cpe, readings, start, end)
            last_reading = readings[-1] if readings else None
            expected = int((end.astimezone(UTC) - start.astimezone(UTC)) / INTERVAL)
            return ERedesCoordinatorData(
                consumption=consumption,
                yesterday_kwh=consumption.total_kwh if readings else None,
                last_interval_average_power_w=(
                    last_reading.value_kwh * 4000 if last_reading else None
                ),
                last_reading=last_reading,
                last_update=now,
                period_start=start,
                period_end=end,
                expected_intervals=expected,
                complete=len(readings) == expected,
            )
        except ERedesAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                "Authentication failed - please update your session cookie"
            ) from err
        except ERedesConnectionError as err:
            raise UpdateFailed(f"Error communicating with E-REDES: {err}") from err
        except ERedesError as err:
            raise UpdateFailed(f"Error fetching data: {err}") from err
