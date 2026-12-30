"""Home Assistant flows, actual platform setup and EasyHAN state events."""

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.eredes.const import DOMAIN
from custom_components.eredes.diagnostics import async_get_config_entry_diagnostics
from tests.test_comparison import ATTRS
from tests.test_coordinator_sensor import NOW, response


async def test_options_require_source_and_save(
    hass,
    mock_config_entry_data,
    mock_setup_entry,  # noqa: ARG001
):
    entry = MockConfigEntry(domain=DOMAIN, data=mock_config_entry_data)
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"easyhan_enabled": True}
    )
    assert result["errors"] == {"easyhan_daily_entity": "entity_required"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "easyhan_enabled": True,
            "easyhan_daily_entity": "sensor.easyhan_diario",
            "energy_source": "easyhan",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["easyhan_daily_entity"] == "sensor.easyhan_diario"
    assert entry.data == mock_config_entry_data


async def test_platform_events_reload_and_unload(hass, mock_config_entry_data):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=mock_config_entry_data,
        options={
            "energy_source": "easyhan",
            "easyhan_enabled": True,
            "easyhan_daily_entity": "sensor.easyhan_diario",
        },
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.easyhan_diario", "1", {**ATTRS, "last_period": "9.6"})
    with (
        patch("custom_components.eredes.coordinator.dt_util.utcnow", return_value=NOW),
        patch("custom_components.eredes.sensor.dt_util.utcnow", return_value=NOW),
        patch(
            "custom_components.eredes.coordinator.ERedesClient.get_consumption",
            return_value=response(),
        ) as get,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        states = hass.states.async_all("sensor")
        official = next(
            s
            for s in states
            if s.attributes.get("data_kind") == "historical"
            and s.attributes.get("unit_of_measurement") == "kWh"
        )
        status = next(
            s for s in states if s.attributes.get("comparison_metric") == "status"
        )
        assert official.state == "9.6"
        assert "state_class" not in official.attributes
        assert status.state == "ok"
        before_calls = get.call_count
        hass.states.async_set(
            "sensor.easyhan_diario", "1", {**ATTRS, "last_period": "12"}
        )
        await hass.async_block_till_done()
        assert hass.states.get(status.entity_id).state == "divergence"
        assert (
            get.call_count == before_calls
        )  # Local changes never trigger API polling.
        diag = await async_get_config_entry_diagnostics(hass, entry)
        assert diag["entry"]["data"]["session_cookie"] == "**REDACTED**"
        assert diag["entry"]["data"]["cpe"] == "**REDACTED**"
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "tolerance_kwh": 100}
        )
        await hass.async_block_till_done()
        assert hass.states.get(status.entity_id).state == "ok"
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        hass.states.async_set("sensor.easyhan_diario", "2", ATTRS)
        await hass.async_block_till_done()
        assert hass.states.get(status.entity_id).state == "unavailable"


async def test_reauthentication_preserves_options(
    hass,
    mock_config_entry_data,
    mock_setup_entry,  # noqa: ARG001
):
    entry = MockConfigEntry(
        domain=DOMAIN, data=mock_config_entry_data, options={"energy_source": "easyhan"}
    )
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.eredes.config_flow.ERedesClient.validate_token",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "homeassistant.config_entries.ConfigEntries.async_reload", return_value=True
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_REAUTH,
                "entry_id": entry.entry_id,
            },
            data=entry.data,
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"session_cookie": "PHPSESSID=new"}
        )
    assert result["reason"] == "reauth_successful"
    assert entry.data["session_cookie"] == "PHPSESSID=new"
    assert entry.data["cpe"] == mock_config_entry_data["cpe"]
    assert entry.options["energy_source"] == "easyhan"


async def test_historical_schedule_and_cancellation(
    hass, mock_config_entry_data, freezer
):
    freezer.move_to(NOW)
    entry = MockConfigEntry(domain=DOMAIN, data=mock_config_entry_data)
    entry.add_to_hass(hass)
    with (
        patch(
            "custom_components.eredes.coordinator.ERedesClient.get_consumption",
            return_value=response(),
        ),
        patch(
            "custom_components.eredes._async_import_historical_data",
            new_callable=AsyncMock,
        ) as importer,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert importer.await_count == 1
        freezer.move_to(NOW + timedelta(hours=6, seconds=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert importer.await_count == 2
        assert await hass.config_entries.async_unload(entry.entry_id)
        freezer.move_to(NOW + timedelta(hours=12, seconds=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert importer.await_count == 2
