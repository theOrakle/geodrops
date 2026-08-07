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
from .const import DOMAIN, LOGGER, UPDATE_INTERVAL_MINUTES


# https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
class GeoDropsDataUpdateCoordinator(DataUpdateCoordinator):
    """Class to manage fetching data from BigQuery."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        client: GeoDropsApiClient,
    ) -> None:
        """Initialize."""
        self.client = client
        super().__init__(
            hass=hass,
            logger=LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=UPDATE_INTERVAL_MINUTES),
        )

    async def _async_update_data(self):
        """Update data via library."""
        try:
            return await self.client.async_get_data()
        except GeoDropsApiClientAuthenticationError as exception:
            raise ConfigEntryAuthFailed(exception) from exception
        except GeoDropsApiClientError as exception:
            raise UpdateFailed(exception) from exception
