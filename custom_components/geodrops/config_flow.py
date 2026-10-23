"""Adds config flow for GeoDrops."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers import selector

from .api import (
    GeoDropsApiClient,
    GeoDropsApiClientAuthenticationError,
    GeoDropsApiClientCommunicationError,
    GeoDropsApiClientError,
)
from .const import (
    CONF_DEVICE_SERIALS,
    CONF_DRY_INDEX,
    CONF_SERVICE_ACCOUNT_PATH,
    CONF_WET_INDEX,
    DEFAULT_DRY_INDEX,
    DEFAULT_WET_INDEX,
    DOMAIN,
    LOGGER,
    MOISTURE_INDEX_MAX,
    MOISTURE_INDEX_MIN,
)


def _parse_serials(raw: str) -> list[str]:
    """Split a comma-separated serials string into a clean list."""
    return [s.strip() for s in raw.split(",") if s.strip()]


def _index_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=MOISTURE_INDEX_MIN,
            max=MOISTURE_INDEX_MAX,
            step=1,
            mode=selector.NumberSelectorMode.SLIDER,
        )
    )


def _options_schema(serials: str, dry_index: int, wet_index: int) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_DEVICE_SERIALS, default=serials): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
            ),
            vol.Required(CONF_DRY_INDEX, default=dry_index): _index_selector(),
            vol.Required(CONF_WET_INDEX, default=wet_index): _index_selector(),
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
        return None, {"base": "invalid_auth"}
    except GeoDropsApiClientCommunicationError as exception:
        LOGGER.error(exception)
        return None, {"base": "cannot_connect"}
    except GeoDropsApiClientError as exception:
        LOGGER.exception(exception)
        return None, {"base": "unknown"}
    return project_id, {}


class GeoDropsFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Config flow for GeoDrops."""

    VERSION = 1

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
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

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication after BigQuery rejected the service account."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the service account key path again (e.g. after rotating the key)."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        if user_input is not None:
            path = user_input[CONF_SERVICE_ACCOUNT_PATH].strip()
            serials = reauth_entry.options.get(CONF_DEVICE_SERIALS) or reauth_entry.data.get(
                CONF_DEVICE_SERIALS, []
            )
            unique_id, errors = await _validate(path, serials)
            if unique_id is not None:
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_SERVICE_ACCOUNT_PATH: path},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SERVICE_ACCOUNT_PATH,
                        default=reauth_entry.data.get(CONF_SERVICE_ACCOUNT_PATH),
                    ): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
                    ),
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GeoDropsOptionsFlowHandler:
        """Create the options flow."""
        return GeoDropsOptionsFlowHandler()


class GeoDropsOptionsFlowHandler(config_entries.OptionsFlowWithReload):
    """Options flow for GeoDrops: edit device serials and the irrigation
    dry/wet moisture-index thresholds after setup.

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
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Edit the device serial list for the existing hub."""
        options = self.config_entry.options
        current = options.get(
            CONF_DEVICE_SERIALS,
            self.config_entry.data.get(CONF_DEVICE_SERIALS, []),
        )
        dry_index = options.get(CONF_DRY_INDEX, DEFAULT_DRY_INDEX)
        wet_index = options.get(CONF_WET_INDEX, DEFAULT_WET_INDEX)
        _errors: dict[str, str] = {}
        if user_input is not None:
            serials = _parse_serials(user_input[CONF_DEVICE_SERIALS])
            dry_index = int(user_input[CONF_DRY_INDEX])
            wet_index = int(user_input[CONF_WET_INDEX])
            if wet_index <= dry_index:
                _errors["base"] = "bad_index"
            else:
                unique_id, _errors = await _validate(
                    self.config_entry.data[CONF_SERVICE_ACCOUNT_PATH], serials
                )
                if unique_id is not None:
                    return self.async_create_entry(
                        data={
                            CONF_DEVICE_SERIALS: serials,
                            CONF_DRY_INDEX: dry_index,
                            CONF_WET_INDEX: wet_index,
                        }
                    )

        serials_default = (
            user_input[CONF_DEVICE_SERIALS]
            if user_input is not None
            else ", ".join(current)
        )
        return self.async_show_form(
            step_id="init",
            data_schema=_options_schema(serials_default, dry_index, wet_index),
            errors=_errors,
        )
