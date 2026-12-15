"""Config flow: one config entry per region (city)."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util import dt as dt_util

from .api import PrayerTimesClient, PrayerTimesError
from .const import (
    CONF_REGION_ID,
    CONF_REGION_NAME,
    CONF_TIME_ZONE,
    DOMAIN,
)
from .coordinator import PrayerTimesConfigEntry

_LOGGER = logging.getLogger(__name__)

NETWORK_ERRORS = (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError)


def _options(
    items: list[dict[str, Any]], prefix: str
) -> tuple[list[SelectOptionDict], dict[str, str]]:
    """Build sorted select options and an id -> name map from an ezanvakti list."""
    names: dict[str, str] = {}
    labels: dict[str, str] = {}
    for item in items:
        item_id = str(item[f"{prefix}ID"])
        local = (item.get(f"{prefix}Adi") or "").strip()
        english = (item.get(f"{prefix}AdiEn") or "").strip()
        names[item_id] = (english or local).title()
        labels[item_id] = (
            f"{english} ({local})" if english and english.casefold() != local.casefold() else (english or local)
        )
    ordered = sorted(names, key=lambda k: names[k].casefold())
    return [SelectOptionDict(value=k, label=labels[k]) for k in ordered], names


def _select(options: list[SelectOptionDict]) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
    )


class PrayerTimesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a region. Repeat the flow to add more cities."""

    VERSION = 1

    def __init__(self) -> None:
        self._country: str | None = None
        self._city: str | None = None
        self._city_name: str | None = None
        self._names: dict[str, str] = {}

    @property
    def _client(self) -> PrayerTimesClient:
        return PrayerTimesClient(async_get_clientsession(self.hass))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: PrayerTimesConfigEntry) -> OptionsFlow:
        return PrayerTimesOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """First dropdown: country. Then city, then district."""
        if user_input is not None:
            self._country = user_input["country"]
            return await self.async_step_city()
        try:
            options, self._names = _options(await self._client.countries(), "Ulke")
        except NETWORK_ERRORS:
            _LOGGER.warning("Could not load the country list, asking for the region ID")
            return await self.async_step_manual()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required("country"): _select(options)}),
        )

    async def async_step_city(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            self._city = user_input["city"]
            self._city_name = self._names.get(self._city)
            return await self.async_step_district()
        try:
            options, self._names = _options(await self._client.cities(self._country), "Sehir")
        except NETWORK_ERRORS:
            _LOGGER.exception("Could not load the city list")
            return self.async_abort(reason="cannot_connect")
        return self.async_show_form(
            step_id="city",
            data_schema=vol.Schema({vol.Required("city"): _select(options)}),
        )

    async def async_step_district(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            region_id = int(user_input["district"])
            district = self._names.get(user_input["district"], str(region_id))
            name = district
            if self._city_name and district.casefold() != self._city_name.casefold():
                name = f"{district}, {self._city_name}"
            return await self._async_create(region_id, name)
        try:
            options, self._names = _options(await self._client.districts(self._city), "Ilce")
        except NETWORK_ERRORS:
            _LOGGER.exception("Could not load the district list")
            return self.async_abort(reason="cannot_connect")
        return self.async_show_form(
            step_id="district",
            data_schema=vol.Schema({vol.Required("district"): _select(options)}),
        )

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            region_id = int(user_input[CONF_REGION_ID])
            await self.async_set_unique_id(str(region_id))
            self._abort_if_unique_id_configured()
            try:
                await self._client.fetch(region_id)
            except PrayerTimesError:
                errors["base"] = "invalid_region"
            else:
                name = user_input.get(CONF_REGION_NAME) or str(region_id)
                return await self._async_create(region_id, name)
        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_REGION_ID): vol.All(vol.Coerce(int), vol.Range(min=1)),
                    vol.Optional(CONF_REGION_NAME): str,
                }
            ),
            errors=errors,
        )

    async def _async_create(self, region_id: int, name: str) -> ConfigFlowResult:
        await self.async_set_unique_id(str(region_id))
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=name,
            data={CONF_REGION_ID: region_id, CONF_REGION_NAME: name},
        )


class PrayerTimesOptionsFlow(OptionsFlow):
    """Time zone per region."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            tz = user_input.get(CONF_TIME_ZONE)
            if tz and dt_util.get_time_zone(tz) is None:
                errors[CONF_TIME_ZONE] = "invalid_time_zone"
            else:
                return self.async_create_entry(data=user_input)
        options = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_TIME_ZONE,
                        default=options.get(CONF_TIME_ZONE, self.hass.config.time_zone),
                    ): str,
                }
            ),
            errors=errors,
        )
