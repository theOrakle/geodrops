"""Constants for geodrops."""
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "geodrops"

CONF_SERVICE_ACCOUNT_PATH = "service_account_path"
CONF_DEVICE_SERIALS = "device_serials"
CONF_DRY_INDEX = "dry_index"
CONF_WET_INDEX = "wet_index"

# Irrigation decision thresholds, in GeoDrops' 0-5 moistureIndex units
# (fleet averages: 0 ~= 53% moisture, 1 ~= 65%, 3 ~= 79%, 5 ~= 95%).
# A spot latches "needs water" at/below DRY_INDEX and only clears once it
# recovers to/above WET_INDEX - the gap is hysteresis so a spot hovering on
# the line doesn't chatter the sprinklers on and off.
DEFAULT_DRY_INDEX = 1
DEFAULT_WET_INDEX = 3
MOISTURE_INDEX_MIN = 0
MOISTURE_INDEX_MAX = 5

# GeoDrops' public BigQuery table (queried against the user's own GCP project).
BIGQUERY_TABLE = "geodrops-prod.db_public.p_sensor_unified"

# Moisture/temp readings land roughly every 3h, battery/status every 6h, plus
# cloud-processing lag. There's no benefit to polling faster than this.
UPDATE_INTERVAL_MINUTES = 20

# How far back to look for the latest reading per device. Generous relative to
# the ~3-6h reporting cadence so a single missed cycle doesn't drop a device.
LOOKBACK_HOURS = 24
