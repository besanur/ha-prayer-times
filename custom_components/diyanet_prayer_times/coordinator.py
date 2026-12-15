"""Coordinator that serves prayer times from a persistent cache."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import PrayerTimesClient, PrayerTimesError, merge_days, prune_days
from .const import (
    CONF_REGION_ID,
    CONF_REGION_NAME,
    CONF_TIME_ZONE,
    DOMAIN,
    MIN_CACHED_DAYS,
    PRAYERS,
    RETRY_AFTER_FAILURE,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

type PrayerTimesConfigEntry = ConfigEntry[PrayerTimesCoordinator]


@dataclass(frozen=True)
class DayTimes:
    """Prayer times of one day as aware datetimes."""

    date: date
    hijri: str
    times: dict[str, datetime]


class PrayerTimesCoordinator(DataUpdateCoordinator[list[dict[str, str]]]):
    """Keep about a month of prayer times per region in a Store.

    The network is only used when the cache has MIN_CACHED_DAYS days or
    fewer left, or does not cover today. A restart reads the cache and does
    not download anything while the cache is fresh.
    """

    config_entry: PrayerTimesConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PrayerTimesConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.data[CONF_REGION_ID]}",
            update_interval=UPDATE_INTERVAL,
        )
        self.region_id: int = int(entry.data[CONF_REGION_ID])
        self.region_name: str = entry.data.get(CONF_REGION_NAME) or str(self.region_id)
        self.client = PrayerTimesClient(async_get_clientsession(hass))
        self.store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{self.region_id}"
        )
        self.last_fetch: datetime | None = None
        self._last_failure: datetime | None = None
        self._cache: list[dict[str, str]] = []

    @property
    def time_zone(self) -> tzinfo:
        name = self.config_entry.options.get(
            CONF_TIME_ZONE, self.config_entry.data.get(CONF_TIME_ZONE)
        )
        return (name and dt_util.get_time_zone(name)) or dt_util.get_default_time_zone()

    def today(self) -> date:
        return dt_util.now(self.time_zone).date()

    async def _async_setup(self) -> None:
        """Load the cached prayer times before the first refresh."""
        stored = await self.store.async_load()
        if stored:
            self._cache = stored.get("days", [])
            if fetched := stored.get("fetched_at"):
                self.last_fetch = dt_util.parse_datetime(fetched)
            _LOGGER.debug(
                "Loaded %s cached days for region %s", len(self._cache), self.region_id
            )

    async def _async_save(self) -> None:
        await self.store.async_save(
            {
                "region_id": self.region_id,
                "region": self.region_name,
                "fetched_at": self.last_fetch.isoformat() if self.last_fetch else None,
                "days": self._cache,
            }
        )

    async def _async_update_data(self) -> list[dict[str, str]]:
        today = self.today()
        pruned = prune_days(self._cache, today)
        pruned_changed = len(pruned) != len(self._cache)
        self._cache = pruned

        covers_today = bool(pruned) and pruned[0]["date"] == today.isoformat()
        needs_fetch = not covers_today or len(pruned) <= MIN_CACHED_DAYS

        if needs_fetch and covers_today and self._last_failure is not None:
            # The cache still works for today; do not hammer the source.
            if dt_util.utcnow() - self._last_failure < RETRY_AFTER_FAILURE:
                needs_fetch = False

        if not needs_fetch:
            if pruned_changed:
                await self._async_save()
            return pruned

        try:
            fresh = await self.client.fetch(self.region_id)
        except PrayerTimesError as err:
            self._last_failure = dt_util.utcnow()
            if covers_today:
                _LOGGER.warning(
                    "Using %s cached days for region %s, refresh failed: %s",
                    len(pruned),
                    self.region_id,
                    err,
                )
                if pruned_changed:
                    await self._async_save()
                return pruned
            raise UpdateFailed(str(err)) from err

        self._last_failure = None
        self.last_fetch = dt_util.utcnow()
        self._cache = prune_days(merge_days(pruned, fresh), today)
        await self._async_save()
        if not self._cache or self._cache[0]["date"] != today.isoformat():
            raise UpdateFailed(f"Source returned no prayer times for {today}")
        return self._cache

    # Helpers for the entities --------------------------------------------

    def day(self, offset: int = 0) -> DayTimes | None:
        """Return the prayer times for today (+offset days)."""
        if not self.data:
            return None
        wanted = (self.today() + timedelta(days=offset)).isoformat()
        raw = next((d for d in self.data if d["date"] == wanted), None)
        if raw is None:
            return None
        day = date.fromisoformat(raw["date"])
        tz = self.time_zone
        times = {}
        for key in PRAYERS:
            hour, minute = (int(p) for p in raw[key].split(":"))
            times[key] = datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz)
        return DayTimes(date=day, hijri=raw.get("hijri", ""), times=times)

    def next_prayer(self, now: datetime | None = None) -> tuple[str, datetime] | None:
        """Return the next prayer (sunrise excluded) after now."""
        now = now or dt_util.now()
        for offset in (0, 1):
            if (day := self.day(offset)) is None:
                continue
            for key in PRAYERS:
                if key == "sun":
                    continue
                if day.times[key] > now:
                    return key, day.times[key]
        return None
