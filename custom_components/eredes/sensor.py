"""Historical displays and read-only EasyHAN comparison sensors."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfEnergy, UnitOfPower
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .comparison import Comparison, compare_daily
from .const import DOMAIN
from .coordinator import ERedesCoordinator, ERedesCoordinatorData
from .periods import INTERVAL, interval_start

if TYPE_CHECKING:
    from collections.abc import Callable

    from homeassistant.core import Event, EventStateChangedData, HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import ERedesConfigEntry


@dataclass(frozen=True, kw_only=True)
class ERedesSensorEntityDescription(SensorEntityDescription):
    """Description for an explicitly historical display sensor."""

    value_fn: Callable[[ERedesCoordinatorData], float | None]


# Preserve existing unique IDs. Historical snapshots have no live state_class:
# dated Energy statistics are written separately through the recorder API.
SENSOR_DESCRIPTIONS = (
    ERedesSensorEntityDescription(
        key="energy",
        translation_key="energy",
        name="Yesterday energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=3,
        value_fn=lambda data: data.yesterday_kwh,
    ),
    ERedesSensorEntityDescription(
        key="power",
        translation_key="power",
        name="Last interval average power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_display_precision=0,
        value_fn=lambda data: data.last_interval_average_power_w,
    ),
)

COMPARISON_DESCRIPTIONS = (
    SensorEntityDescription(
        key="easyhan_kwh",
        translation_key="easyhan_kwh",
        name="EasyHAN yesterday",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=3,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="difference_kwh",
        translation_key="difference_kwh",
        name="Energy difference",
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=3,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="difference_percent",
        translation_key="difference_percent",
        name="Energy difference percent",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    SensorEntityDescription(
        key="status",
        translation_key="comparison_status",
        name="Comparison status",
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: ERedesConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up historical sensors and optional comparison."""
    coordinator = entry.runtime_data.coordinator
    entities: list[SensorEntity] = [
        ERedesSensor(coordinator, description) for description in SENSOR_DESCRIPTIONS
    ]
    if entry.options.get("easyhan_enabled", False):
        entities.extend(
            ERedesComparisonSensor(coordinator, description)
            for description in COMPARISON_DESCRIPTIONS
        )
    async_add_entities(entities)


class ERedesSensor(CoordinatorEntity[ERedesCoordinator], SensorEntity):
    """Preserved E-REDES entity with accurate time metadata."""

    entity_description: ERedesSensorEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: ERedesCoordinator,
        description: ERedesSensorEntityDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.cpe}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.cpe)},
            name=f"E-REDES Meter {coordinator.cpe[-8:]}",
            manufacturer="E-REDES",
            model="Smart Meter",
            configuration_url="https://balcaodigital.e-redes.pt",
        )

    @property
    def native_value(self) -> float | None:
        data: ERedesCoordinatorData | None = self.coordinator.data
        if data is None:
            return None
        return self.entity_description.value_fn(data)

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        data: ERedesCoordinatorData | None = self.coordinator.data
        if data is None:
            return None
        attrs: dict[str, Any] = {
            "cpe": self.coordinator.cpe,
            "last_update": data.last_update.isoformat(),
            "period_start": data.period_start.isoformat(),
            "period_end": data.period_end.isoformat(),
            "reference_date": data.period_start.date().isoformat(),
            "readings_count": len(data.consumption.readings),
            "expected_intervals": data.expected_intervals,
            "complete": data.complete,
            "data_kind": "historical",
            "energy_source": self.coordinator.config_entry.options.get(
                "energy_source", "eredes"
            ),
            "external_statistic_id": self.coordinator.statistic_id,
        }
        if self.entity_description.key == "power" and data.last_reading:
            start = interval_start(
                data.last_reading, self.coordinator.interval_convention
            )
            attrs.update(
                {
                    "reading_timestamp": data.last_reading.timestamp.isoformat(),
                    "interval_start": start.isoformat(),
                    "interval_end": (start + INTERVAL).isoformat(),
                    "interval_minutes": 15,
                    "is_live": False,
                }
            )
        return attrs


class ERedesComparisonSensor(CoordinatorEntity[ERedesCoordinator], SensorEntity):
    """Diagnostics only: never sum sources or write Energy statistics."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: ERedesCoordinator, description: SensorEntityDescription
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.cpe}_comparison_{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, coordinator.cpe)})

    def _comparison(self) -> Comparison:
        options = self.coordinator.config_entry.options
        source = self.hass.states.get(options.get("easyhan_daily_entity", ""))
        return compare_daily(
            self.coordinator.data if self.coordinator.last_update_success else None,
            source.state if source else None,
            source.attributes if source else {},
            options,
            dt_util.utcnow(),
            self.coordinator.timezone,
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        entity_id = self.coordinator.config_entry.options.get("easyhan_daily_entity")
        if entity_id:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass,
                    [entity_id],
                    self._source_changed,
                )
            )

    @callback
    def _source_changed(self, _event: Event[EventStateChangedData]) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        # Status remains readable when E-REDES is unavailable.
        return self.entity_description.key == "status" or self.native_value is not None

    @property
    def native_value(self) -> float | str | None:
        result = self._comparison()
        values: dict[str, float | str | None] = {
            "status": result.status,
            "easyhan_kwh": result.easyhan_kwh,
            "difference_kwh": result.difference_kwh,
            "difference_percent": result.difference_percent,
        }
        return values[self.entity_description.key]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data: ERedesCoordinatorData | None = self.coordinator.data
        options = self.coordinator.config_entry.options
        return {
            "source_entity": options.get("easyhan_daily_entity"),
            "cpe": self.coordinator.cpe,
            "comparison_metric": self.entity_description.key,
            "reference_date": data.period_start.date().isoformat()
            if data is not None
            else None,
            "status": self._comparison().status,
            "formula": "EasyHAN - E-REDES",
            "tolerance_kwh": options.get("tolerance_kwh", 0.5),
            "tolerance_percent": options.get("tolerance_percent", 5.0),
            "energy_source": options.get("energy_source", "eredes"),
            "used_for_energy_totals": False,
        }
