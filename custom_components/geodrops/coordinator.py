"""DataUpdateCoordinator for geodrops."""
from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    GeoDropsApiClient,
    GeoDropsApiClientAuthenticationError,
    GeoDropsApiClientError,
)
from .const import (
    DEFAULT_DRY_INDEX,
    DEFAULT_WET_INDEX,
    DOMAIN,
    LOGGER,
    UPDATE_INTERVAL_MINUTES,
)
from .enrich import enrich_device_data, resolve_dry_latch


# https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
class GeoDropsDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching data from BigQuery."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        client: GeoDropsApiClient,
        dry_index: int = DEFAULT_DRY_INDEX,
        wet_index: int = DEFAULT_WET_INDEX,
    ) -> None:
        """Initialize."""
        self.client = client
        self._dry_index = dry_index
        self._wet_index = wet_index
        # Per-serial hysteresis latch: True once a spot has dried past
        # dry_index, cleared only when it recovers past wet_index. Survives
        # polls (not HA restarts - a restart re-derives within a cycle).
        self._dry_latch: dict[str, bool] = {}
        # Fleet-wide irrigation rollup, refreshed every poll. Read by the
        # GeoDropsIrrigationNeeded binary_sensor.
        self.irrigation: dict = {
            "needed": False,
            "dry_serials": [],
            "dry_but_raining_serials": [],
            "not_reporting_serials": [],
            "evaluated_serials": [],
            "dry_index": dry_index,
            "wet_index": wet_index,
        }
        super().__init__(
            hass=hass,
            logger=LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=UPDATE_INTERVAL_MINUTES),
        )

    async def _async_update_data(self):
        """Update data via library."""
        try:
            data = await self.client.async_get_data()
        except GeoDropsApiClientAuthenticationError as exception:
            raise ConfigEntryAuthFailed(exception) from exception
        except GeoDropsApiClientError as exception:
            raise UpdateFailed(exception) from exception

        enriched = {serial: enrich_device_data(row) for serial, row in data.items()}
        self._apply_irrigation_decision(enriched)
        return enriched

    def _apply_irrigation_decision(self, enriched: dict[str, dict]) -> None:
        """Fill in each row's isDry/needsWater and the fleet rollup.

        The decision keys on GeoDrops' calibrated `moistureIndex` (0-5), not
        the DW_M_LOW flag (which fires even on wet soil). A spot votes for
        water when it's latched dry, the reading is trustworthy, and it
        isn't raining there.
        """
        dry_now: list[str] = []
        dry_but_raining: list[str] = []
        not_reporting: list[str] = []

        # Forget serials that are no longer configured/reporting.
        self._dry_latch = {
            s: v for s, v in self._dry_latch.items() if s in enriched
        }

        for serial, row in sorted(enriched.items()):
            valid = bool(row.get("readingValid"))
            latched = resolve_dry_latch(
                row.get("moistureIndex"),
                self._dry_latch.get(serial, False),
                self._dry_index,
                self._wet_index,
            )
            self._dry_latch[serial] = latched
            row["isDry"] = latched if valid else None
            raining = bool(row.get("isRaining"))
            needs_water = latched and valid and not raining
            row["needsWater"] = needs_water

            if not valid:
                not_reporting.append(serial)
            elif needs_water:
                dry_now.append(serial)
            elif latched and raining:
                dry_but_raining.append(serial)

        self.irrigation = {
            "needed": bool(dry_now),
            "dry_serials": dry_now,
            "dry_but_raining_serials": dry_but_raining,
            "not_reporting_serials": not_reporting,
            "evaluated_serials": sorted(enriched),
            "dry_index": self._dry_index,
            "wet_index": self._wet_index,
        }
