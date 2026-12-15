"""Parser tests."""

from datetime import date

from custom_components.diyanet_prayer_times.api import (
    merge_days,
    parse_ezanvakti_json,
    prune_days,
)


def test_parse_ezanvakti() -> None:
    days = parse_ezanvakti_json(
        [
            {
                "MiladiTarihKisa": "15.12.2026",
                "HicriTarihUzun": "5 Recep 1448",
                "Imsak": "06:28",
                "Gunes": "08:14",
                "Ogle": "12:09",
                "Ikindi": "13:52",
                "Aksam": "15:54",
                "Yatsi": "17:33",
            }
        ]
    )
    assert days == [
        {
            "date": "2026-12-15",
            "hijri": "5 Recep 1448",
            "fajr": "06:28",
            "sun": "08:14",
            "dhuhr": "12:09",
            "asr": "13:52",
            "maghrib": "15:54",
            "isha": "17:33",
        }
    ]


def test_prune_and_merge() -> None:
    old = [{"date": "2026-12-14"}, {"date": "2026-12-15", "v": 1}]
    new = [{"date": "2026-12-15", "v": 2}, {"date": "2026-12-16"}]
    merged = merge_days(old, new)
    assert [d["date"] for d in merged] == ["2026-12-14", "2026-12-15", "2026-12-16"]
    assert merged[1]["v"] == 2
    assert [d["date"] for d in prune_days(merged, date(2026, 12, 15))] == [
        "2026-12-15",
        "2026-12-16",
    ]


async def test_client_fetch(hass, aioclient_mock) -> None:
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from custom_components.diyanet_prayer_times.api import (
        PrayerTimesClient,
        PrayerTimesError,
    )

    aioclient_mock.get(
        "https://ezanvakti.emushaf.net/vakitler/9541",
        json=[
            {
                "MiladiTarihKisa": "15.12.2026",
                "HicriTarihUzun": "5 Recep 1448",
                "Imsak": "06:28",
                "Gunes": "08:14",
                "Ogle": "12:09",
                "Ikindi": "13:52",
                "Aksam": "15:54",
                "Yatsi": "17:33",
            }
        ],
    )
    aioclient_mock.get("https://ezanvakti.emushaf.net/vakitler/1", status=502)
    client = PrayerTimesClient(async_get_clientsession(hass))
    days = await client.fetch(9541)
    assert days[0]["dhuhr"] == "12:09"
    try:
        await client.fetch(1)
    except PrayerTimesError:
        pass
    else:
        raise AssertionError("expected PrayerTimesError")
