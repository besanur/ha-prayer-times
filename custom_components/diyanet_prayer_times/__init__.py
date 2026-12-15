"""Diyanet Prayer Times integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store

from .const import CONF_REGION_ID, DOMAIN, STORAGE_VERSION
from .coordinator import PrayerTimesConfigEntry, PrayerTimesCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: PrayerTimesConfigEntry) -> bool:
    """Set up one region (city) from a config entry."""
    coordinator = PrayerTimesCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _midnight(_now) -> None:
        # Drop yesterday from the cache and move the sensors to the new day.
        hass.async_create_task(coordinator.async_refresh())

    entry.async_on_unload(
        async_track_time_change(hass, _midnight, hour=0, minute=0, second=5)
    )
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: PrayerTimesConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PrayerTimesConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: PrayerTimesConfigEntry) -> None:
    """Delete the cache file when a region is removed."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.data[CONF_REGION_ID]}").async_remove()
