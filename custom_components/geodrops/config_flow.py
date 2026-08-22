"""Adds config flow for GeoDrops."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers import selector

from .api import (
    GeoDropsApiClient,
    GeoDropsApiClientAuthenticationError,
    GeoDropsApiClientCommunicationError,
    GeoDropsApiClientError,
)
from .const import CONF_DEVICE_SERIALS, CONF_SERVICE_ACCOUNT_PATH, DOMAIN, LOGGER


def _parse_serials(raw: str) -> list[str]:
    """Split a comma-separated serials string into a clean list."""
    return [s.strip() for s in raw.split(",") if s.strip()]


def _serials_schema(default: str) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_DEVICE_SERIALS, default=default): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
            ),
        }
    )


async def _validate(
    service_account_path: str, device_serials: list[str]
) -> tuple[str | None, dict[str, str]]:
    """Validate credentials/serials. Returns (unique_id, errors); unique_id is None on failure."""
    if not device_serials:
        return None, {"base": "no_serials"}
    try:
        client = GeoDropsApiClient(
            service_account_path=service_account_path,
            device_serials=device_serials,
        )
        project_id = await client.async_get_project_id()
        await client.async_validate()
    except GeoDropsApiClientAuthenticationError as exception:
        LOGGER.warning(exception)
        return None, {"base": "auth"}
    except GeoDropsApiClientCommunicationError as exception:
        LOGGER.error(exception)
        return None, {"base": "connection"}
    except GeoDropsApiClientError as exception:
        LOGGER.exception(exception)
        return None, {"base": "unknown"}
    return project_id, {}


class GeoDropsFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for GeoDrops."""

    VERSION = 1

    async def async_step_user(
        self,
        user_input: dict | None = None,
    ) -> config_entries.FlowResult:
        """Handle a flow initialized by the user."""
        _errors = {}
        if user_input is not None:
            service_account_path = user_input[CONF_SERVICE_ACCOUNT_PATH].strip()
            serials = _parse_serials(user_input[CONF_DEVICE_SERIALS])
            unique_id, _errors = await _validate(service_account_path, serials)
            if unique_id is not None:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="GeoDrops",
                    data={CONF_SERVICE_ACCOUNT_PATH: service_account_path},
                    options={CONF_DEVICE_SERIALS: serials},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SERVICE_ACCOUNT_PATH,
                        default=(user_input or {}).get(
                            CONF_SERVICE_ACCOUNT_PATH,
                            "/config/geodrops-service-account.json",
                        ),
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
                    ),
                    vol.Required(
                        CONF_DEVICE_SERIALS,
                        default=(user_input or {}).get(CONF_DEVICE_SERIALS, ""),
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
                    ),
                }
            ),
            errors=_errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GeoDropsOptionsFlowHandler:
        """Create the options flow."""
        return GeoDropsOptionsFlowHandler()


class GeoDropsOptionsFlowHandler(config_entries.OptionsFlowWithReload):
    """Options flow for GeoDrops: lets device serials be edited after setup.

    self.config_entry is provided by the base class - do not set it manually
    (that pattern is deprecated as of recent HA versions). Subclassing
    OptionsFlowWithReload (rather than plain OptionsFlow) makes HA reload the
    entry safely via its own state machine after options are saved - a
    hand-rolled update-listener doing unload+setup directly hits
    ConfigEntryError, since async_config_entry_first_refresh() requires the
    entry to be in SETUP_IN_PROGRESS, not LOADED.
    """

    async def async_step_init(
        self,
        user_input: dict | None = None,
    ) -> config_entries.FlowResult:
        """Edit the device serial list for the existing hub."""
        current = self.config_entry.options.get(
            CONF_DEVICE_SERIALS,
            self.config_entry.data.get(CONF_DEVICE_SERIALS, []),
        )
        _errors: dict[str, str] = {}
        if user_input is not None:
            serials = _parse_serials(user_input[CONF_DEVICE_SERIALS])
            unique_id, _errors = await _validate(
                self.config_entry.data[CONF_SERVICE_ACCOUNT_PATH], serials
            )
            if unique_id is not None:
                return self.async_create_entry(data={CONF_DEVICE_SERIALS: serials})

        return self.async_show_form(
            step_id="init",
            data_schema=_serials_schema(
                default=(user_input or {}).get(CONF_DEVICE_SERIALS, ", ".join(current))
            ),
            errors=_errors,
        )
