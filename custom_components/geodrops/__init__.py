"""Custom integration to integrate GeoDrops with Home Assistant.

For more details about this integration, please refer to
https://github.com/theOrakle/geodrops
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .api import GeoDropsApiClient
from .const import CONF_DEVICE_SERIALS, CONF_SERVICE_ACCOUNT_PATH, DOMAIN
from .coordinator import GeoDropsDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
]


# https://developers.home-assistant.io/docs/config_entries_index/#setting-up-an-entry
async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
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

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator = GeoDropsDataUpdateCoordinator(
        hass=hass,
        client=GeoDropsApiClient(
            service_account_path=entry.data[CONF_SERVICE_ACCOUNT_PATH],
            device_serials=device_serials,
        ),
    )
    coordinator.config_entry = entry
    # https://developers.home-assistant.io/docs/integration_fetching_data#coordinated-single-api-poll-for-data-for-all-entities
    await coordinator.async_config_entry_first_refresh()

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Handle removal of an entry."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return unloaded


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry."""
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)
