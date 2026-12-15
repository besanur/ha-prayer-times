"""Sensors for Diyanet prayer times."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, PRAYERS
from .coordinator import PrayerTimesConfigEntry, PrayerTimesCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PrayerTimesConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [
        PrayerTimeSensor(coordinator, key) for key in PRAYERS
    ]
    entities.append(NextPrayerSensor(coordinator))
    entities.append(HijriDateSensor(coordinator))
    async_add_entities(entities)


class PrayerTimesEntity(CoordinatorEntity[PrayerTimesCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: PrayerTimesCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.region_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(coordinator.region_id))},
            name=coordinator.region_name,
            manufacturer="Diyanet İşleri Başkanlığı",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"https://namazvakitleri.diyanet.gov.tr/de-DE/{coordinator.region_id}",
        )


class PrayerTimeSensor(PrayerTimesEntity, SensorEntity):
    """Today's time of one prayer, as a timestamp."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: PrayerTimesCoordinator, key: str) -> None:
        super().__init__(coordinator, key)
        self._key = key

    @property
    def native_value(self) -> datetime | None:
        day = self.coordinator.day(0)
        return day.times[self._key] if day else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tomorrow = self.coordinator.day(1)
        return {"tomorrow": tomorrow.times[self._key].isoformat() if tomorrow else None}


class NextPrayerSensor(PrayerTimesEntity, SensorEntity):
    """Time of the next prayer; switches over at each prayer time."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: PrayerTimesCoordinator) -> None:
        super().__init__(coordinator, "next_prayer")
        self._unsub: CALLBACK_TYPE | None = None
        self._next: tuple[str, datetime] | None = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._cancel)
        self._recalculate()

    @callback
    def _cancel(self) -> None:
        if self._unsub:
            self._unsub()
            self._unsub = None

    @callback
    def _recalculate(self) -> None:
        self._cancel()
        self._next = self.coordinator.next_prayer(dt_util.now())
        if self._next:
            self._unsub = async_track_point_in_time(
                self.hass, self._at_prayer_time, self._next[1]
            )

    @callback
    def _at_prayer_time(self, _now: datetime) -> None:
        self._unsub = None
        self._recalculate()
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._recalculate()
        super()._handle_coordinator_update()

    @property
    def native_value(self) -> datetime | None:
        return self._next[1] if self._next else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"prayer": self._next[0] if self._next else None}


class HijriDateSensor(PrayerTimesEntity, SensorEntity):
    """Today's Hijri date as given by the source."""

    def __init__(self, coordinator: PrayerTimesCoordinator) -> None:
        super().__init__(coordinator, "hijri_date")

    @property
    def native_value(self) -> str | None:
        day = self.coordinator.day(0)
        return day.hijri if day and day.hijri else None
