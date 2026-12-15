"""Setup, caching and sensor tests."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.diyanet_prayer_times.api import PrayerTimesError
from custom_components.diyanet_prayer_times.const import DOMAIN

from .conftest import make_days

FETCH = "custom_components.diyanet_prayer_times.api.PrayerTimesClient.fetch"


@pytest.fixture
async def setup_tz(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-15 09:00:00+01:00")


def _entry(region_id: int = 11002, name: str = "Berlin") -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=str(region_id),
        title=name,
        data={"region_id": region_id, "region_name": name},
    )


async def test_setup_creates_sensors_and_cache(
    hass: HomeAssistant, setup_tz, hass_storage
) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    today = dt_util.now().date()
    with patch(FETCH, AsyncMock(return_value=make_days(today, 30))) as fetch:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert fetch.call_count == 1
    assert entry.state is ConfigEntryState.LOADED

    state = hass.states.get("sensor.berlin_fajr")
    assert state is not None
    assert dt_util.parse_datetime(state.state) == dt_util.parse_datetime(
        "2026-12-15T06:07:00+01:00"
    )
    assert state.attributes["tomorrow"].startswith("2026-12-16T06:07")

    nxt = hass.states.get("sensor.berlin_next_prayer")
    assert nxt.attributes["prayer"] == "dhuhr"
    assert dt_util.parse_datetime(nxt.state) == dt_util.parse_datetime(
        "2026-12-15T12:53:00+01:00"
    )
    assert hass.states.get("sensor.berlin_hijri_date").state.startswith("1 Jumada")

    stored = hass_storage[f"{DOMAIN}.11002"]["data"]
    assert len(stored["days"]) == 30


async def test_next_prayer_moves_on(
    hass: HomeAssistant, setup_tz, freezer: FrozenDateTimeFactory
) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(FETCH, AsyncMock(return_value=make_days(dt_util.now().date(), 30))):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        freezer.move_to("2026-12-15 12:53:01+01:00")
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert hass.states.get("sensor.berlin_next_prayer").attributes["prayer"] == "asr"


async def test_restart_uses_cache_without_fetch(
    hass: HomeAssistant, setup_tz, hass_storage
) -> None:
    hass_storage[f"{DOMAIN}.11002"] = {
        "version": 1,
        "key": f"{DOMAIN}.11002",
        "data": {"days": make_days(dt_util.now().date() - timedelta(days=2), 30)},
    }
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(FETCH, AsyncMock()) as fetch:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    fetch.assert_not_called()
    assert hass.states.get("sensor.berlin_hijri_date").state.startswith("3 ")
    # Past days were pruned from the store.
    assert len(hass_storage[f"{DOMAIN}.11002"]["data"]["days"]) == 28


async def test_refetch_when_cache_runs_low(
    hass: HomeAssistant, setup_tz, hass_storage
) -> None:
    today = dt_util.now().date()
    hass_storage[f"{DOMAIN}.11002"] = {
        "version": 1,
        "key": f"{DOMAIN}.11002",
        "data": {"days": make_days(today, 10)},
    }
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(FETCH, AsyncMock(return_value=make_days(today, 30))) as fetch:
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert fetch.call_count == 1
    assert len(hass_storage[f"{DOMAIN}.11002"]["data"]["days"]) == 30


async def test_failed_refresh_falls_back_to_cache(
    hass: HomeAssistant, setup_tz, hass_storage
) -> None:
    today = dt_util.now().date()
    hass_storage[f"{DOMAIN}.11002"] = {
        "version": 1,
        "key": f"{DOMAIN}.11002",
        "data": {"days": make_days(today, 5)},
    }
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(FETCH, AsyncMock(side_effect=PrayerTimesError("down"))):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.berlin_fajr").state != "unavailable"


async def test_no_cache_and_failure_retries_setup(hass: HomeAssistant, setup_tz) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    with patch(FETCH, AsyncMock(side_effect=PrayerTimesError("down"))):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_two_cities(hass: HomeAssistant, setup_tz, hass_storage) -> None:
    today = dt_util.now().date()
    berlin, istanbul = _entry(), _entry(9541, "Istanbul")
    berlin.add_to_hass(hass)
    istanbul.add_to_hass(hass)
    with patch(FETCH, AsyncMock(return_value=make_days(today, 30))):
        await hass.config_entries.async_setup(berlin.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get("sensor.berlin_isha")
    assert hass.states.get("sensor.istanbul_isha")
    assert f"{DOMAIN}.9541" in hass_storage and f"{DOMAIN}.11002" in hass_storage


async def test_time_zone_option(hass: HomeAssistant, setup_tz) -> None:
    entry = _entry(9541, "Istanbul")
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={"time_zone": "Europe/Istanbul"})
    with patch(FETCH, AsyncMock(return_value=make_days(dt_util.now().date(), 30))):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    state = hass.states.get("sensor.istanbul_fajr")
    # 06:07 in Istanbul (UTC+3) is 04:07 in Berlin.
    assert dt_util.parse_datetime(state.state) == dt_util.parse_datetime(
        "2026-12-15T03:07:00+00:00"
    )
