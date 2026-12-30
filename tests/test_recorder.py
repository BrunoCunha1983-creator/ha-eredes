"""Exercise the actual HA recorder with an isolated SQLite database."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.recorder.statistics import get_last_statistics
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.eredes.historical import async_import_historical_data
from tests.test_coordinator_sensor import NOW, START, response


@pytest.fixture
def mock_recorder_before_hass(recorder_db_url):
    """Prepare recorder before the autouse custom-integration hass fixture."""


async def test_real_recorder_roundtrip(recorder_mock, hass):
    """Use actual HA recorder code and in-memory SQLite (API remains mocked)."""
    co = SimpleNamespace(
        config_entry=SimpleNamespace(options={}),
        statistic_id="eredes:recorder_test_energy",
        cpe="TEST",
        interval_convention="end",
        timezone=START.tzinfo,
        client=SimpleNamespace(get_consumption=AsyncMock(return_value=response(8))),
    )
    with patch("custom_components.eredes.historical.dt_util.utcnow", return_value=NOW):
        await async_import_historical_data(hass, co)
        await async_wait_recording_done(hass)
        before = await recorder_mock.async_add_executor_job(
            get_last_statistics,
            hass,
            1,
            co.statistic_id,
            True,
            {"sum"},
        )
        assert before[co.statistic_id][0]["sum"] == pytest.approx(0.8)
        await async_import_historical_data(hass, co)
        await async_wait_recording_done(hass)
        after = await recorder_mock.async_add_executor_job(
            get_last_statistics,
            hass,
            1,
            co.statistic_id,
            True,
            {"sum"},
        )
        assert after == before
