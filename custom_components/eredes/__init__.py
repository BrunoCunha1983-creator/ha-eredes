"""The E-REDES integration."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_time_interval

from .coordinator import ERedesCoordinator

if TYPE_CHECKING:
    from asyncio import Task

    from homeassistant.core import HomeAssistant

    from .eredes_api import ERedesClient

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR]


@dataclass
class ERedesData:
    """Runtime data for E-REDES integration."""

    coordinator: ERedesCoordinator
    client: ERedesClient


type ERedesConfigEntry = ConfigEntry[ERedesData]


async def async_setup_entry(hass: HomeAssistant, entry: ERedesConfigEntry) -> bool:
    """Set up E-REDES from a config entry."""
    _LOGGER.debug("E-REDES: Setting up integration...")
    coordinator = ERedesCoordinator(hass, entry)

    # Fetch initial data
    await coordinator.async_config_entry_first_refresh()

    # Store runtime data
    entry.runtime_data = ERedesData(
        coordinator=coordinator,
        client=coordinator.client,
    )

    # Set up platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _LOGGER.debug("E-REDES: Platforms set up, scheduling historical import...")

    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    # Config-entry tasks are cancelled on unload/reload; only one import at a time.
    historical_task: Task[None] | None = None

    @callback
    def schedule_import(_now: datetime | None = None) -> None:
        nonlocal historical_task
        if entry.options.get("energy_source", "eredes") == "eredes" and (
            historical_task is None or historical_task.done()
        ):
            historical_task = entry.async_create_background_task(
                hass,
                _async_import_historical_data(hass, entry, coordinator),
                "eredes_historical_import",
            )

    schedule_import()
    entry.async_on_unload(
        async_track_time_interval(
            hass,
            schedule_import,
            timedelta(hours=6),
        )
    )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ERedesConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_import_historical_data(
    hass: HomeAssistant,
    _entry: ERedesConfigEntry,
    coordinator: ERedesCoordinator,
) -> None:
    """Import historical data in the background."""
    from .historical import async_import_historical_data  # noqa: PLC0415

    _LOGGER.debug("Starting historical data import task for CPE %s", coordinator.cpe)
    try:
        await async_import_historical_data(hass, coordinator)
        _LOGGER.debug("Historical data import task completed")
    except Exception:
        _LOGGER.exception("Failed to import historical data")


async def _async_options_updated(hass: HomeAssistant, entry: ERedesConfigEntry) -> None:
    """Apply comparison/source options without changing credentials or CPE."""
    await hass.config_entries.async_reload(entry.entry_id)
