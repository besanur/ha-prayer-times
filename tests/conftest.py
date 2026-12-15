"""Shared fixtures."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def make_days(start: date, count: int) -> list[dict[str, str]]:
    return [
        {
            "date": (start + timedelta(days=i)).isoformat(),
            "hijri": f"{i + 1} Jumada al-Akhirah 1448",
            "fajr": "06:07",
            "sun": "07:33",
            "dhuhr": "12:53",
            "asr": "15:36",
            "maghrib": "18:02",
            "isha": "19:23",
        }
        for i in range(count)
    ]
