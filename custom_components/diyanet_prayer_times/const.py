"""Constants for the Diyanet Prayer Times integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "diyanet_prayer_times"

CONF_REGION_ID: Final = "region_id"
CONF_REGION_NAME: Final = "region_name"
CONF_TIME_ZONE: Final = "time_zone"

# Prayer keys in chronological order. They are used for entity keys,
# the cached data and the translation keys.
PRAYERS: Final = ("fajr", "sun", "dhuhr", "asr", "maghrib", "isha")

STORAGE_VERSION: Final = 1

# Same rule as the old add-on: refetch only when ten days or fewer are left.
MIN_CACHED_DAYS: Final = 10

# How often the coordinator looks at the cache. A look is free while the
# cache is fresh; it only goes to the network when the rule above says so.
UPDATE_INTERVAL: Final = timedelta(hours=6)

# After a failed download, wait this long before trying again while the
# cache still covers today.
RETRY_AFTER_FAILURE: Final = timedelta(hours=1)
