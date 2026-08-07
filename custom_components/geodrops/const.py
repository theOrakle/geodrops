"""Constants for geodrops."""
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "geodrops"

CONF_SERVICE_ACCOUNT_PATH = "service_account_path"
CONF_DEVICE_SERIALS = "device_serials"

# GeoDrops' public BigQuery table (queried against the user's own GCP project).
BIGQUERY_TABLE = "geodrops-prod.db_public.p_sensor_unified"

# Moisture/temp readings land roughly every 3h, battery/status every 6h, plus
# cloud-processing lag. There's no benefit to polling faster than this.
UPDATE_INTERVAL_MINUTES = 20

# How far back to look for the latest reading per device. Generous relative to
# the ~3-6h reporting cadence so a single missed cycle doesn't drop a device.
LOOKBACK_HOURS = 24
