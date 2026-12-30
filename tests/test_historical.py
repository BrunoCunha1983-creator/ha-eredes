"""Historical aggregation and append-only imports do not duplicate consumption."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.eredes.historical import (
    _aggregate_to_hourly_statistics,
    async_import_historical_data,
)
from tests.test_coordinator_sensor import END, NOW, START, response


def test_deduplicate_and_resume_sum():
    readings = response(8).readings
    stats = _aggregate_to_hourly_statistics(
        readings + readings, START, END, initial_sum=100
    )
    assert len(stats) == 2
    assert stats[0]["start"] == START
    assert stats[-1]["sum"] == pytest.approx(100.8)


def test_gap_does_not_invent_zero_or_skip_ahead():
    readings = response(12).readings
    del readings[5]
    stats = _aggregate_to_hourly_statistics(readings, START, END)
    assert len(stats) == 1
    assert not _aggregate_to_hourly_statistics(
        readings, START + timedelta(hours=1), END, require_start=True
    )


async def test_import_uses_external_namespace_and_stored_baseline(hass):
    hass.config.components.add("recorder")
    co = SimpleNamespace(
        config_entry=SimpleNamespace(options={}),
        statistic_id="eredes:test_energy",
        cpe="TEST",
        interval_convention="end",
        timezone=START.tzinfo,
        client=SimpleNamespace(get_consumption=AsyncMock(return_value=response(8))),
    )
    recorder = MagicMock()
    recorder.async_add_executor_job = AsyncMock(
        return_value={
            co.statistic_id: [
                {"start": (START - timedelta(hours=1)).timestamp(), "sum": 42}
            ]
        }
    )
    with (
        patch(
            "custom_components.eredes.historical.get_instance", return_value=recorder
        ),
        patch(
            "custom_components.eredes.historical.async_add_external_statistics"
        ) as add,
        patch("custom_components.eredes.historical.dt_util.utcnow", return_value=NOW),
    ):
        await async_import_historical_data(hass, co)
        metadata, stats = add.call_args.args[1:]
        assert metadata["source"] == "eredes"
        assert metadata["statistic_id"] == "eredes:test_energy"
        assert stats[0]["start"] == START
        assert stats[-1]["sum"] == pytest.approx(42.8)
        # Repeat after recorder persisted the last submitted hour: no double count.
        recorder.async_add_executor_job.return_value = {
            co.statistic_id: [
                {"start": stats[-1]["start"].timestamp(), "sum": stats[-1]["sum"]}
            ]
        }
        add.reset_mock()
        await async_import_historical_data(hass, co)
        add.assert_not_called()


async def test_easyhan_mode_never_imports(hass):
    co = SimpleNamespace(
        config_entry=SimpleNamespace(options={"energy_source": "easyhan"}),
        client=MagicMock(),
    )
    await async_import_historical_data(hass, co)
    co.client.get_consumption.assert_not_called()
