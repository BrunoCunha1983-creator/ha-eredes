"""Read-only comparisons refuse mismatched periods and invalid source data."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.eredes.comparison import compare_daily
from custom_components.eredes.coordinator import ERedesCoordinatorData
from tests.test_coordinator_sensor import END, NOW, START, response

TZ = ZoneInfo("Europe/Lisbon")
OPTIONS = {"easyhan_enabled": True, "tolerance_kwh": 0.5, "tolerance_percent": 5}
ATTRS = {
    "status": "collecting",
    "last_period": "10",
    "last_reset": END.isoformat(),
    "next_reset": (END + timedelta(days=1)).isoformat(),
    "unit_of_measurement": "kWh",
}


def data(value=10, complete=True):
    return ERedesCoordinatorData(
        response(), value, 400, None, NOW, START, END, 96, complete
    )


def compare(d=None, attrs=None, options=None, state="1"):
    return compare_daily(
        d or data(),
        state,
        ATTRS if attrs is None else attrs,
        OPTIONS if options is None else options,
        NOW,
        TZ,
    )


def test_equal_and_signed_difference():
    assert compare().status == "ok"
    result = compare(data(8))
    assert result.status == "divergence"
    assert result.difference_kwh == 2
    assert result.difference_percent == 25
    assert compare(data(12)).difference_kwh == -2


def test_threshold_requires_both():
    assert compare(data(9.6)).status == "ok"
    assert (
        compare(
            data(10),
            {**ATTRS, "last_period": "10.6"},
            {**OPTIONS, "tolerance_percent": 10},
        ).status
        == "ok"
    )


@pytest.mark.parametrize(
    ("unit", "value"), [("Wh", "10000"), ("kWh", "10"), ("MWh", "0.01")]
)
def test_units(unit, value):
    assert (
        compare(
            attrs={**ATTRS, "unit_of_measurement": unit, "last_period": value}
        ).easyhan_kwh
        == 10
    )


@pytest.mark.parametrize("state", [None, "unknown", "unavailable"])
def test_source_unavailable(state):
    assert compare(state=state).status == "easyhan_unavailable"


@pytest.mark.parametrize("value", ["unknown", "nan", "inf", "-1", None])
def test_invalid_values(value):
    assert compare(attrs={**ATTRS, "last_period": value}).status == "invalid_value"


def test_bad_unit_and_incomplete_day():
    assert compare(attrs={**ATTRS, "unit_of_measurement": "W"}).status == "invalid_unit"
    result = compare(data(3, complete=False))
    assert result.status == "eredes_incomplete"
    assert result.difference_kwh is None


@pytest.mark.parametrize("attribute", ["last_reset", "next_reset"])
def test_wrong_period(attribute):
    assert (
        compare(attrs={**ATTRS, attribute: START.isoformat()}).status
        == "period_mismatch"
    )
    assert (
        compare(attrs={**ATTRS, attribute: "2026-12-30T00:00:00"}).status
        == "period_mismatch"
    )


def test_stale_official_and_disabled():
    old = data()
    old.period_start -= timedelta(days=1)
    assert compare(old).status == "eredes_stale"
    assert compare(options={}).status == "disabled"


def test_zero_denominator_is_not_fabricated_percent():
    result = compare(data(0), {**ATTRS, "last_period": "0"})
    assert result.status == "ok"
    assert result.difference_percent is None
    assert compare(data(0)).status == "divergence"


def test_tariff_or_paused_meter_not_compared():
    assert compare(attrs={**ATTRS, "tariff": "peak"}).status == "invalid_meter"
    assert compare(attrs={**ATTRS, "status": "paused"}).status == "invalid_meter"
