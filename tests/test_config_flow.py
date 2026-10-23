"""Tests for the GeoDrops config and options flows."""
from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.geodrops.api import (
    GeoDropsApiClientAuthenticationError,
    GeoDropsApiClientCommunicationError,
    GeoDropsApiClientError,
)
from custom_components.geodrops.const import (
    CONF_DEVICE_SERIALS,
    CONF_DRY_INDEX,
    CONF_SERVICE_ACCOUNT_PATH,
    CONF_WET_INDEX,
    DOMAIN,
)

USER_INPUT = {
    CONF_SERVICE_ACCOUNT_PATH: " /config/key.json ",
    CONF_DEVICE_SERIALS: "SN1, SN2",
}
ERRORS = [
    (GeoDropsApiClientAuthenticationError("bad"), "invalid_auth"),
    (GeoDropsApiClientCommunicationError("down"), "cannot_connect"),
    (GeoDropsApiClientError("boom"), "unknown"),
]


async def test_user_flow_creates_entry(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """A working service account creates an entry keyed by the GCP project."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_SERVICE_ACCOUNT_PATH: "/config/key.json"}
    assert result["options"] == {CONF_DEVICE_SERIALS: ["SN1", "SN2"]}
    assert result["result"].unique_id == "my-project"


async def test_user_flow_requires_a_serial(hass: HomeAssistant, mock_client: MagicMock) -> None:
    """An empty serial list is rejected without touching BigQuery."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_DEVICE_SERIALS: " , "}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "no_serials"}
    mock_client.async_validate.assert_not_awaited()


@pytest.mark.parametrize(("exception", "error"), ERRORS)
async def test_user_flow_errors_recover(
    hass: HomeAssistant, mock_client: MagicMock, exception: Exception, error: str
) -> None:
    """Each failure shows its error and the flow can still finish afterwards."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    mock_client.async_validate.side_effect = exception
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_client.async_validate.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_duplicate_aborts(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """The same GCP project cannot be added twice."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth_flow_updates_path(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """Re-authentication stores the new key path and reloads."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SERVICE_ACCOUNT_PATH: "/config/new.json"}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.data[CONF_SERVICE_ACCOUNT_PATH] == "/config/new.json"


async def test_reauth_flow_rejects_other_project(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """A key from a different GCP project must not take over this entry."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    mock_client.async_get_project_id.return_value = "other-project"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SERVICE_ACCOUNT_PATH: "/config/other.json"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"


@pytest.mark.parametrize(("exception", "error"), ERRORS)
async def test_reauth_flow_errors_recover(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    exception: Exception,
    error: str,
) -> None:
    """A failed re-authentication shows the error and can be retried."""
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    mock_client.async_validate.side_effect = exception
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SERVICE_ACCOUNT_PATH: "/config/x.json"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_client.async_validate.side_effect = None
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_SERVICE_ACCOUNT_PATH: "/config/x.json"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"


async def test_options_flow_saves(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """Serials and thresholds can be edited after setup."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_DEVICE_SERIALS: "SN1, SN9", CONF_DRY_INDEX: 2, CONF_WET_INDEX: 4},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options == {
        CONF_DEVICE_SERIALS: ["SN1", "SN9"],
        CONF_DRY_INDEX: 2,
        CONF_WET_INDEX: 4,
    }


async def test_options_flow_rejects_inverted_thresholds(
    hass: HomeAssistant, mock_client: MagicMock, mock_config_entry: MockConfigEntry
) -> None:
    """The watered-enough index must be above the needs-water index."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_DEVICE_SERIALS: "SN1", CONF_DRY_INDEX: 3, CONF_WET_INDEX: 3},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "bad_index"}


@pytest.mark.parametrize(("exception", "error"), ERRORS)
async def test_options_flow_errors(
    hass: HomeAssistant,
    mock_client: MagicMock,
    mock_config_entry: MockConfigEntry,
    exception: Exception,
    error: str,
) -> None:
    """A validation failure while editing options is reported on the form."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    mock_client.async_validate.side_effect = exception
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_DEVICE_SERIALS: "SN1", CONF_DRY_INDEX: 1, CONF_WET_INDEX: 3},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
