"""API parsing must retain timezones and reject misleading zero data."""

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from custom_components.eredes.eredes_api import ERedesClient, ERedesError


def payload(value=0.1, unit="kwh", timestamp="2026-12-29T00:15:00Z"):
    return {
        "Body": {
            "Success": True,
            "Result": {
                "utilitiesDevices": [
                    {
                        "meterLoadCurves": [
                            {
                                "register": "A+",
                                "loadCurves": [
                                    {
                                        "loadCurveTimestamp": timestamp,
                                        "meterLoadCurve": value,
                                        "meterLoadCurveUnitMeasurement": unit,
                                    }
                                ],
                            }
                        ]
                    }
                ]
            },
        }
    }


def parse(data):
    return ERedesClient(MagicMock(), "")._parse_consumption_response(
        "TEST",
        data,
        datetime(2026, 12, 29, tzinfo=UTC),
        datetime(2026, 12, 30, tzinfo=UTC),
    )


def test_aware_timestamp_and_units():
    reading = parse(payload()).readings[0]
    assert reading.value_kwh == 0.1
    assert reading.timestamp.tzinfo == UTC
    assert parse(payload(100, "wh")).total_kwh == 0.1
    assert (
        parse(payload(timestamp="2026-12-29T01:15:00+01:00")).readings[0].timestamp
        == reading.timestamp
    )


@pytest.mark.parametrize(
    ("value", "unit"), [(1, "W"), ("bad", "kwh"), (-1, "wh"), ("nan", "kwh")]
)
def test_bad_energy_fails(value, unit):
    with pytest.raises(ERedesError):
        parse(payload(value, unit))


def test_unsuccessful_response_is_not_zero():
    with pytest.raises(ERedesError):
        parse({"Body": {"Success": False}})


def test_export_register_not_added():
    result = payload()
    result["Body"]["Result"]["utilitiesDevices"][0]["meterLoadCurves"][0][
        "register"
    ] = "A-"
    assert parse(result).readings == []
