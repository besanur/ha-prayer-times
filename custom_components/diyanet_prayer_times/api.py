"""Client for the ezanvakti API (https://ezanvakti.emushaf.net/docs).

The API serves the times published by Diyanet as local wall-clock times
of the region. The data is normalised into plain dicts so it can be cached in a
Home Assistant Store as JSON:

    {
        "date": "2026-12-15",
        "hijri": "24 Jumada al-Akhirah 1448",
        "fajr": "06:07", "sun": "07:33", "dhuhr": "12:53",
        "asr": "15:36", "maghrib": "18:02", "isha": "19:23",
    }
"""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import date, datetime
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

EZANVAKTI_URL = "https://ezanvakti.emushaf.net"
TIMEOUT = aiohttp.ClientTimeout(total=30)
HEADERS = {"User-Agent": "Mozilla/5.0 (HomeAssistant; diyanet_prayer_times)"}

_TIME_RE = re.compile(r"^\d{1,2}:\d{2}$")


class PrayerTimesError(Exception):
    """Raised when no source returned usable prayer times."""


def _parse_date(value: str) -> str:
    """Turn dd.MM.yyyy into an ISO date string."""
    return datetime.strptime(value.strip(), "%d.%m.%Y").date().isoformat()


def _parse_time(value: str) -> str:
    value = value.strip()
    if not _TIME_RE.match(value):
        raise ValueError(f"Not a time: {value!r}")
    hour, minute = value.split(":")
    return f"{int(hour):02d}:{minute}"


def parse_ezanvakti_json(payload: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Parse the response of ezanvakti /vakitler/{id}."""
    mapping = {
        "fajr": "Imsak",
        "sun": "Gunes",
        "dhuhr": "Ogle",
        "asr": "Ikindi",
        "maghrib": "Aksam",
        "isha": "Yatsi",
    }
    days = []
    for item in payload:
        day = {
            "date": _parse_date(item["MiladiTarihKisa"]),
            "hijri": item.get("HicriTarihUzun") or "",
        }
        for key, field in mapping.items():
            day[key] = _parse_time(item[field])
        days.append(day)
    if not days:
        raise PrayerTimesError("ezanvakti returned no prayer times")
    return days


class PrayerTimesClient:
    """Fetch prayer times and locations from the ezanvakti API."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def _get_json(self, path: str) -> Any:
        async with self._session.get(
            f"{EZANVAKTI_URL}{path}", headers=HEADERS, timeout=TIMEOUT
        ) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)

    async def fetch(self, region_id: int) -> list[dict[str, str]]:
        """Fetch about a month of prayer times for a district (ilce) ID."""
        try:
            payload = await self._get_json(f"/vakitler/{region_id}")
            if not isinstance(payload, list):
                raise PrayerTimesError("Unexpected ezanvakti response")
            return parse_ezanvakti_json(payload)
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, ValueError, TypeError) as err:
            raise PrayerTimesError(
                f"Could not fetch prayer times for region {region_id}: {err}"
            ) from err

    # Location lookup for the config flow ---------------------------------

    async def countries(self) -> list[dict[str, Any]]:
        return await self._get_json("/ulkeler")

    async def cities(self, country_id: str) -> list[dict[str, Any]]:
        return await self._get_json(f"/sehirler/{country_id}")

    async def districts(self, city_id: str) -> list[dict[str, Any]]:
        return await self._get_json(f"/ilceler/{city_id}")


def prune_days(days: list[dict[str, str]], today: date) -> list[dict[str, str]]:
    """Drop days before today and keep the list sorted by date."""
    iso_today = today.isoformat()
    return sorted((d for d in days if d["date"] >= iso_today), key=lambda d: d["date"])


def merge_days(
    cached: list[dict[str, str]], fresh: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Merge freshly fetched days into the cache; fresh data wins."""
    by_date = {d["date"]: d for d in cached}
    by_date.update({d["date"]: d for d in fresh})
    return [by_date[k] for k in sorted(by_date)]
