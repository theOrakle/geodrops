"""Adds config flow for GeoDrops."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .api import (
    GeoDropsApiClient,
    GeoDropsApiClientAuthenticationError,
    GeoDropsApiClientCommunicationError,
    GeoDropsApiClientError,
)
from .const import CONF_DEVICE_SERIALS, CONF_SERVICE_ACCOUNT_PATH, DOMAIN, LOGGER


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
            serials = [
                s.strip() for s in user_input[CONF_DEVICE_SERIALS].split(",") if s.strip()
            ]
            try:
                if not serials:
                    raise GeoDropsApiClientError("At least one device serial is required")
                unique_id = await self._test_credentials(
                    service_account_path=service_account_path,
                    device_serials=serials,
                )
            except GeoDropsApiClientAuthenticationError as exception:
                LOGGER.warning(exception)
                _errors["base"] = "auth"
            except GeoDropsApiClientCommunicationError as exception:
                LOGGER.error(exception)
                _errors["base"] = "connection"
            except GeoDropsApiClientError as exception:
                LOGGER.exception(exception)
                _errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="GeoDrops",
                    data={
                        CONF_SERVICE_ACCOUNT_PATH: service_account_path,
                        CONF_DEVICE_SERIALS: serials,
                    },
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

    async def _test_credentials(
        self, service_account_path: str, device_serials: list[str]
    ) -> str:
        """Validate credentials and return a unique id for this account."""
        client = GeoDropsApiClient(
            service_account_path=service_account_path,
            device_serials=device_serials,
        )
        project_id = await client.async_get_project_id()
        await client.async_validate()
        return project_id
