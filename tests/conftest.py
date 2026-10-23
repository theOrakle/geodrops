"""Shared fixtures for the GeoDrops tests."""
from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.geodrops.const import (
    CONF_DEVICE_SERIALS,
    CONF_DRY_INDEX,
    CONF_SERVICE_ACCOUNT_PATH,
    CONF_WET_INDEX,
    DOMAIN,
)

pytest_plugins = "pytest_homeassistant_custom_component"

SERIAL = "SN1"
KEY_PATH = "/config/geodrops-service-account.json"

ROW = {
    "mfgSn": SERIAL,
    "mfgPn": "GD-100",
    "moisturePct": 55.0,
    "moistureIndex": 0,
    "qcn": 1,
    "temperatureCSurface": 18.2,
    "nextAction": "",
    "isRaining": False,
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow Home Assistant to load the custom integration under test."""


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return a GeoDrops config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="GeoDrops",
        unique_id="my-project",
        data={CONF_SERVICE_ACCOUNT_PATH: KEY_PATH},
        options={CONF_DEVICE_SERIALS: [SERIAL], CONF_DRY_INDEX: 1, CONF_WET_INDEX: 3},
    )


@pytest.fixture
def mock_client() -> Generator[MagicMock]:
    """Patch the GeoDrops API client everywhere it is constructed."""
    with (
        patch("custom_components.geodrops.GeoDropsApiClient") as client_cls,
        patch("custom_components.geodrops.config_flow.GeoDropsApiClient", new=client_cls),
    ):
        client = client_cls.return_value
        client.device_serials = [SERIAL]
        client.async_get_project_id = AsyncMock(return_value="my-project")
        client.async_validate = AsyncMock()
        client.async_get_data = AsyncMock(return_value={SERIAL: dict(ROW)})
        yield client
