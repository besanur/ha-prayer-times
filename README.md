# 🕋 Diyanet Prayer Times for Home Assistant

Islamic prayer times of the [Presidency of Religious Affairs (Diyanet)](https://namazvakitleri.diyanet.gov.tr/),
fetched from the [ezanvakti API](https://ezanvakti.emushaf.net/docs), as a native Home Assistant integration. It replaces the
[Prayer Times add-on](https://github.com/besanur/homeassistant-addons/tree/main/prayer-times):
no add-on container, no REST sensor and no template sensors any more.

- Set up in the UI (config flow), in English, German or Turkish
- Several cities: add the integration once per city
- Prayer times are cached on disk, so a restart does not download anything
- Locations (country, city, district) and times from the ezanvakti API

## Installation

### Marketplace / HACS

1. In Home Assistant open **Marketplace** (HACS on versions before 2026.11), menu ⋮ → **Custom repositories**.
2. Add `https://github.com/besanur/ha-prayer-times` as type **Integration**.
3. Install **Diyanet Prayer Times** and restart Home Assistant.

### Manual

Copy `custom_components/diyanet_prayer_times` into the `custom_components` folder of your
Home Assistant configuration and restart.

## Configuration

**Settings → Devices & services → Add integration → Diyanet Prayer Times**, then pick
**country → city → district** from three dropdowns (lists come from the ezanvakti API).

If the location list cannot be loaded, the flow asks for the region ID instead: open
https://namazvakitleri.diyanet.gov.tr, pick your location and copy the number from the address bar
(for `.../tr-TR/9541/istanbul-icin-namaz-vakti` it is **9541**).

Repeat for every further city. Each city is its own device.

Options per city (**Configure**):

| Option | Meaning |
| --- | --- |
| Time zone | Time zone of the city. Defaults to your Home Assistant time zone; set e.g. `Europe/Istanbul` for a city in another time zone. |

## Entities

Per city, e.g. for *Berlin*:

| Entity | State |
| --- | --- |
| `sensor.berlin_fajr`, `_sunrise`, `_dhuhr`, `_asr`, `_maghrib`, `_isha` | Today's time (timestamp). Attribute `tomorrow`. |
| `sensor.berlin_next_prayer` | Time of the next prayer. Attribute `prayer` (`fajr`, `dhuhr`, `asr`, `maghrib`, `isha`). |
| `sensor.berlin_hijri_date` | Today's Hijri date |

Entity names follow your language (German: Imsak, Sonnenaufgang, Öğle, …), the entity IDs
are created from the names when the city is added.

## Caching

Each city keeps about a month of prayer times in `.storage/diyanet_prayer_times.<region_id>`.

- On start the cache is read; nothing is downloaded while it still covers today and more than 10 days.
- Past days are removed every night after midnight.
- With 10 days or fewer left (or a gap at today), the next month is downloaded and merged in.
- If the download fails while the cache still covers today, the cached times are used and
  the download is retried after an hour.
- Removing a city deletes its cache file.

## Migrating from the add-on

The old example used a REST sensor plus template sensors such as `sensor.diyanet_ogle_namazi`
that turn `True` at prayer time. With the integration, trigger directly on the timestamp sensors:

```yaml
automation:
  - alias: Ezan on TV
    triggers:
      - trigger: time
        at:
          - sensor.berlin_fajr
          - sensor.berlin_dhuhr
          - sensor.berlin_asr
          - sensor.berlin_maghrib
          - sensor.berlin_isha
    actions:
      - action: media_player.play_media
        target:
          entity_id: media_player.tv
        data:
          media_content_id: >
            media-source://media_source/local/{{ trigger.entity_id.split('_')[-1] }}.mp3
          media_content_type: audio/mp3
```

A text like the old `namaz_vakti` sensor ("Öğle: 12:53"):

```yaml
template:
  - sensor:
      - name: Namaz vakti
        state: >
          {{ state_attr('sensor.berlin_next_prayer', 'prayer') }}:
          {{ as_timestamp(states('sensor.berlin_next_prayer')) | timestamp_custom('%H:%M') }}
```

When everything works, uninstall the add-on. The ESPHome display can read the same
sensors through the Home Assistant API (`platform: homeassistant`).

## Development

```bash
pip install -r requirements_test.txt
pytest
```
