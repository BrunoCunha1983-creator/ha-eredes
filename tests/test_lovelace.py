"""Render the delivered native Markdown card with the HA template engine."""

from pathlib import Path

import yaml
from homeassistant.helpers.template import Template


def test_card_renders_missing_and_complete_states(hass):
    config = yaml.safe_load(Path("examples/lovelace_eredes_easyhan.yaml").read_text())
    template = Template(
        config["content"].replace("SUBSTITUIR_PELO_TEU_CPE", "TEST"), hass
    )
    assert "Configura o CPE" in template.async_render()
    hass.states.async_set(
        "sensor.official",
        "10",
        {
            "cpe": "TEST",
            "data_kind": "historical",
            "unit_of_measurement": "kWh",
            "reference_date": "2026-12-29",
            "complete": True,
            "readings_count": 96,
            "expected_intervals": 96,
        },
    )
    hass.states.async_set(
        "sensor.comparison", "ok", {"cpe": "TEST", "comparison_metric": "status"}
    )
    rendered = template.async_render()
    assert "2026-12-29" in rendered
    assert "Dentro das tolerâncias" in rendered
    assert "96/96" in rendered
    assert "10 kWh" in rendered
