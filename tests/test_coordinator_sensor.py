"""Exercise actual coordinator and sensor classes with mocked API transport."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.eredes.coordinator import ERedesCoordinator
from custom_components.eredes.eredes_api import (
    ERedesAuthenticationError,
    ERedesConnectionError,
)
from custom_components.eredes.eredes_api.models import (
    ConsumptionData,
    ConsumptionReading,
)
from custom_components.eredes.sensor import SENSOR_DESCRIPTIONS, ERedesSensor

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)
START = datetime(2026, 12, 29, tzinfo=UTC)
END = START + timedelta(days=1)


def response(count=96, wh=100):
    return ConsumptionData(
        "TEST",
        [
            ConsumptionReading(START + timedelta(minutes=15 * (i + 1)), wh)
            for i in range(count)
        ],
        START,
        END,
    )


@pytest.fixture
async def coordinator(hass, mock_config_entry_data):
    entry = MockConfigEntry(domain="eredes", data=mock_config_entry_data)
    entry.add_to_hass(hass)
    return ERedesCoordinator(hass, entry)


@pytest.mark.parametrize(
    ("count", "wh", "energy", "power", "complete"),
    [
        (96, 100, 9.6, 400, True),
        (2, 100, 0.2, 400, False),
        (96, 0, 0, 0, True),
        (0, 0, None, None, False),
    ],
)
async def test_historical_semantics(  # noqa: PLR0917
    coordinator, count, wh, energy, power, complete
):
    coordinator.client.get_consumption = AsyncMock(return_value=response(count, wh))
    with patch("custom_components.eredes.coordinator.dt_util.utcnow", return_value=NOW):
        data = await coordinator._async_update_data()
    assert data.yesterday_kwh == (pytest.approx(energy) if energy is not None else None)
    assert data.last_interval_average_power_w == power
    assert data.complete is complete
    assert data.period_start == START
    assert data.period_end == END
    coordinator.client.get_consumption.assert_awaited_once_with(
        coordinator.cpe, START, END
    )
    coordinator.async_set_updated_data(data)
    energy_entity, power_entity = [
        ERedesSensor(coordinator, d) for d in SENSOR_DESCRIPTIONS
    ]
    assert energy_entity.unique_id == f"{coordinator.cpe}_energy"
    assert power_entity.unique_id == f"{coordinator.cpe}_power"
    assert energy_entity.state_class is None
    assert power_entity.state_class is None
    assert energy_entity.available is (count > 0)
    if count:
        attrs = power_entity.extra_state_attributes
        assert attrs["reading_timestamp"] == data.last_reading.timestamp.isoformat()
        assert attrs["is_live"] is False
        assert attrs["reference_date"] == "2026-12-29"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (ERedesAuthenticationError("expired"), ConfigEntryAuthFailed),
        (ERedesConnectionError("offline"), UpdateFailed),
    ],
)
async def test_error_mapping(coordinator, error, expected):
    coordinator.client.get_consumption = AsyncMock(side_effect=error)
    with pytest.raises(expected):
        await coordinator._async_update_data()
