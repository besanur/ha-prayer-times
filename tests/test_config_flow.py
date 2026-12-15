"""Config flow tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import aiohttp
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.diyanet_prayer_times.api import PrayerTimesError
from custom_components.diyanet_prayer_times.const import DOMAIN

CLIENT = "custom_components.diyanet_prayer_times.api.PrayerTimesClient"
SETUP = "custom_components.diyanet_prayer_times.async_setup_entry"


async def test_search_flow(hass: HomeAssistant) -> None:
    with (
        patch(f"{CLIENT}.countries", AsyncMock(return_value=[
            {"UlkeAdi": "ALMANYA", "UlkeAdiEn": "GERMANY", "UlkeID": "13"},
            {"UlkeAdi": "TÜRKİYE", "UlkeAdiEn": "TURKEY", "UlkeID": "2"},
        ])),
        patch(f"{CLIENT}.cities", AsyncMock(return_value=[
            {"SehirAdi": "BERLIN", "SehirAdiEn": "BERLIN", "SehirID": "877"},
        ])),
        patch(f"{CLIENT}.districts", AsyncMock(return_value=[
            {"IlceAdi": "BERLIN", "IlceAdiEn": "BERLIN", "IlceID": "11002"},
        ])),
        patch(SETUP, return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["step_id"] == "user"
        assert [o["label"] for o in result["data_schema"].schema["country"].config["options"]] == [
            "GERMANY (ALMANYA)",
            "TURKEY (TÜRKİYE)",
        ]
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"country": "13"})
        assert result["step_id"] == "city"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"city": "877"})
        assert result["step_id"] == "district"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"district": "11002"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Berlin"
    assert result["data"] == {"region_id": 11002, "region_name": "Berlin"}
    assert result["result"].unique_id == "11002"


async def test_manual_flow(hass: HomeAssistant) -> None:
    with patch(f"{CLIENT}.countries", AsyncMock(side_effect=aiohttp.ClientError)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
    assert result["step_id"] == "manual"
    with patch(f"{CLIENT}.fetch", AsyncMock(side_effect=PrayerTimesError("x"))):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"region_id": 1})
    assert result["errors"] == {"base": "invalid_region"}
    with patch(f"{CLIENT}.fetch", AsyncMock(return_value=[])), patch(SETUP, return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"region_id": 9541, "region_name": "Istanbul"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Istanbul"


async def test_duplicate_city_aborts(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id="9541", data={"region_id": 9541}).add_to_hass(hass)
    with patch(f"{CLIENT}.countries", AsyncMock(side_effect=aiohttp.ClientError)):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
    assert result["step_id"] == "manual"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"region_id": 9541})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="9541", data={"region_id": 9541})
    entry.add_to_hass(hass)
    with patch(SETUP, return_value=True):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"time_zone": "Mars/Base"}
        )
        assert result["errors"] == {"time_zone": "invalid_time_zone"}
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"time_zone": "Europe/Istanbul"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"time_zone": "Europe/Istanbul"}
