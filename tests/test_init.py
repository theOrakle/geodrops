"""Tests for GeoDrops setup, unload and entities."""
from __future__ import annotations

from unittest.mock import MagicMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.geodrops.api import (
    GeoDropsApiClientAuthenticationError,
    GeoDropsApiClientCommunicationError,
)
from custom_components.geodrops.const import (
    CONF_DEVICE_SERIALS,
    CONF_SERVICE_ACCOUNT_PATH,
    DOMAIN,
)

from .conftest import KEY_PATH, SERIAL


async def test_setup_and_unload(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """The entry loads, creates the device and entities, and unloads cleanly."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.LOADED

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, SERIAL), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.manufacturer == "GeoDrops"
    assert device.model == "GD-100"

    assert hass.states.get("sensor.geodrops_sn1_moisture").state == "55.0"
    assert hass.states.get("binary_sensor.geodrops_sn1_needs_water").state == "on"
    hub = hass.states.get("binary_sensor.geodrops_irrigation_needed")
    assert hub.state == "on"
    assert hub.attributes["dry_serials"] == [SERIAL]

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_legacy_serials_migrate_to_options(
    hass: HomeAssistant, mock_client: MagicMock
) -> None:
    """Serials stored in entry.data by older versions move into options."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="my-project",
        data={CONF_SERVICE_ACCOUNT_PATH: KEY_PATH, CONF_DEVICE_SERIALS: [SERIAL]},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.options[CONF_DEVICE_SERIALS] == [SERIAL]


async def test_setup_retries_when_bigquery_unreachable(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """A connection failure at setup is retried, not a hard error."""
    mock_client.async_get_data.side_effect = GeoDropsApiClientCommunicationError("down")
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_starts_reauth_on_rejected_key(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """A rejected service account starts a re-authentication flow."""
    mock_client.async_get_data.side_effect = GeoDropsApiClientAuthenticationError("bad")
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == ["reauth"]
