"""Custom integration to integrate GeoDrops with Home Assistant.

For more details about this integration, please refer to
https://github.com/theOrakle/geodrops
"""
from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .api import GeoDropsApiClient
from .const import (
    CONF_DEVICE_SERIALS,
    CONF_DRY_INDEX,
    CONF_SERVICE_ACCOUNT_PATH,
    CONF_WET_INDEX,
    DEFAULT_DRY_INDEX,
    DEFAULT_WET_INDEX,
)
from .coordinator import GeoDropsConfigEntry, GeoDropsDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
]


# https://developers.home-assistant.io/docs/config_entries_index/#setting-up-an-entry
async def async_setup_entry(hass: HomeAssistant, entry: GeoDropsConfigEntry) -> bool:
    """Set up this integration using UI."""
    # Device serials live in entry.options so they're editable after setup
    # (see config_flow.py's options flow). Entries created before that existed
    # only have them in entry.data - fall back and migrate silently.
    device_serials = entry.options.get(CONF_DEVICE_SERIALS) or entry.data.get(
        CONF_DEVICE_SERIALS, []
    )
    if CONF_DEVICE_SERIALS not in entry.options and device_serials:
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, CONF_DEVICE_SERIALS: device_serials}
        )

    coordinator = GeoDropsDataUpdateCoordinator(
        hass,
        entry,
        GeoDropsApiClient(
            service_account_path=entry.data[CONF_SERVICE_ACCOUNT_PATH],
            device_serials=device_serials,
        ),
        dry_index=entry.options.get(CONF_DRY_INDEX, DEFAULT_DRY_INDEX),
        wet_index=entry.options.get(CONF_WET_INDEX, DEFAULT_WET_INDEX),
    )
    # Raises ConfigEntryNotReady (retry) or ConfigEntryAuthFailed (reauth).
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GeoDropsConfigEntry) -> bool:
    """Handle removal of an entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
