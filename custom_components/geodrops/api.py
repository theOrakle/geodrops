"""GeoDrops API Client.

Queries GeoDrops' public BigQuery table directly (GeoDrops has no HA
integration or REST API of their own; BigQuery is the interface they point
developers to). The BigQuery Python client is synchronous, so every call is
run in a thread via asyncio.to_thread.
"""
from __future__ import annotations

import asyncio
from typing import Any

from google.api_core.exceptions import BadRequest, Forbidden, GoogleAPIError, Unauthorized
from google.cloud import bigquery
from google.oauth2 import service_account

from .const import BIGQUERY_TABLE, LOGGER, LOOKBACK_HOURS

_SELECT_FIELDS = (
    "deviceId", "mfgSn", "mfgPn", "date",
    "moisturePct", "moistureIndex",
    "moisturePctDepth1", "moisturePctDepth2", "moisturePctDepth3",
    "temperatureCSurface", "temperatureCDepth1", "temperatureCDepth2", "temperatureCDepth3",
    "miscBattPercent", "miscIsBattPoorQuality", "miscSensorSyncDelayHour",
    "avg7dSunExposureHourPerDay",
    "qcn", "qcnDepth1", "qcnDepth2", "qcnDepth3",
    "isRaining", "irrConfidencePct", "deviceRssiDbM", "nextAction",
)

# Columns the query itself depends on (filter, ordering, keying rows by
# serial). If GeoDrops renames one of these there is nothing sensible to fall
# back to, so we fail loudly. Every other column in _SELECT_FIELDS is optional:
# GeoDrops has changed this public table's schema before, and a missing
# optional column should only blank the sensors that use it, not the whole hub.
_REQUIRED_COLUMNS = ("mfgSn", "date", "createdAtOrigin")


class GeoDropsApiClientError(Exception):
    """Exception to indicate a general API error."""


class GeoDropsApiClientCommunicationError(GeoDropsApiClientError):
    """Exception to indicate a communication error."""


class GeoDropsApiClientAuthenticationError(GeoDropsApiClientError):
    """Exception to indicate an authentication error."""


class GeoDropsApiClient:
    """GeoDrops API Client."""

    def __init__(
        self,
        service_account_path: str,
        device_serials: list[str],
    ) -> None:
        """Initialize. Credentials are loaded lazily on first use."""
        self._service_account_path = service_account_path
        self._device_serials = device_serials
        self._bq_client: bigquery.Client | None = None
        # Columns of the live table we'll actually select; resolved lazily.
        self._columns: list[str] | None = None
        self._was_empty = False

    @property
    def device_serials(self) -> list[str]:
        """Serials this client was configured to fetch."""
        return list(self._device_serials)

    def _ensure_client(self) -> bigquery.Client:
        """Load credentials and build the BigQuery client. Blocking — call from a thread."""
        if self._bq_client is not None:
            return self._bq_client
        try:
            credentials = service_account.Credentials.from_service_account_file(
                self._service_account_path,
                scopes=["https://www.googleapis.com/auth/bigquery"],
            )
        except FileNotFoundError as exception:
            raise GeoDropsApiClientAuthenticationError(
                f"Service account file not found: {self._service_account_path}"
            ) from exception
        except ValueError as exception:
            raise GeoDropsApiClientAuthenticationError(
                f"Invalid service account file: {exception}"
            ) from exception
        self._bq_client = bigquery.Client(credentials=credentials, project=credentials.project_id)
        return self._bq_client

    def _resolve_columns(self, client: bigquery.Client, refresh: bool = False) -> list[str]:
        """Return the wanted columns that exist in the live table.

        Uses table metadata (a free API call, no bytes scanned) so a column
        GeoDrops renamed or dropped just drops out of the query.
        """
        if self._columns is not None and not refresh:
            return self._columns
        try:
            table = client.get_table(BIGQUERY_TABLE)
        except (Forbidden, Unauthorized) as exception:
            raise GeoDropsApiClientAuthenticationError(
                f"BigQuery permission error reading table schema: {exception}"
            ) from exception
        except GoogleAPIError as exception:
            raise GeoDropsApiClientCommunicationError(
                f"Could not read GeoDrops table schema: {exception}"
            ) from exception
        live = {field.name for field in table.schema}
        missing_required = [c for c in _REQUIRED_COLUMNS if c not in live]
        if missing_required:
            raise GeoDropsApiClientError(
                "GeoDrops changed their public table: required column(s) "
                f"{', '.join(missing_required)} no longer exist"
            )
        missing = [c for c in _SELECT_FIELDS if c not in live]
        if missing:
            LOGGER.warning(
                "GeoDrops' table no longer has column(s) %s; the sensors that "
                "use them will be unavailable until they return",
                ", ".join(missing),
            )
        self._columns = [c for c in _SELECT_FIELDS if c in live]
        return self._columns

    def _sync_query(self) -> list[dict[str, Any]]:
        """Run the latest-reading-per-device query. Blocking — call from a thread."""
        client = self._ensure_client()
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ArrayQueryParameter("serials", "STRING", self._device_serials),
            ]
        )
        for attempt in (1, 2):
            columns = self._resolve_columns(client, refresh=attempt == 2)
            query = f"""
                SELECT {", ".join(columns)}
                FROM `{BIGQUERY_TABLE}`
                WHERE mfgSn IN UNNEST(@serials)
                  AND createdAtOrigin > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {LOOKBACK_HOURS} HOUR)
                QUALIFY ROW_NUMBER() OVER (PARTITION BY mfgSn ORDER BY date DESC) = 1
            """
            try:
                rows = list(client.query(query, job_config=job_config).result())
                return [dict(row.items()) for row in rows]
            except (Forbidden, Unauthorized) as exception:
                raise GeoDropsApiClientAuthenticationError(
                    f"BigQuery permission error: {exception}"
                ) from exception
            except BadRequest as exception:
                # The schema can change between our cached lookup and now.
                if attempt == 1 and "Unrecognized name" in str(exception):
                    LOGGER.warning("GeoDrops table columns changed; refreshing the schema")
                    continue
                raise GeoDropsApiClientCommunicationError(
                    f"BigQuery query failed: {exception}"
                ) from exception
            except GoogleAPIError as exception:
                raise GeoDropsApiClientCommunicationError(
                    f"BigQuery query failed: {exception}"
                ) from exception
        raise GeoDropsApiClientCommunicationError("BigQuery query failed after a schema refresh")

    async def async_get_project_id(self) -> str:
        """Return the GCP project id the service account authenticates against."""

        def _load() -> str:
            return self._ensure_client().project

        return await asyncio.to_thread(_load)

    async def async_validate(self) -> None:
        """Validate credentials/query access by running the real query once."""
        await asyncio.to_thread(self._sync_query)

    async def async_get_data(self) -> dict[str, dict[str, Any]]:
        """Get the latest reading for each configured device, keyed by serial (mfgSn)."""
        rows = await asyncio.to_thread(self._sync_query)
        data: dict[str, dict[str, Any]] = {}
        for row in rows:
            serial = row.get("mfgSn")
            if not serial:
                continue
            data[serial] = row
        if not data:
            # Warn once per outage rather than every poll: the table can sit
            # empty for a long time if GeoDrops' pipeline stalls.
            log = LOGGER.debug if self._was_empty else LOGGER.warning
            log(
                "No GeoDrops data in the last %s hours for configured serials: %s",
                LOOKBACK_HOURS,
                self._device_serials,
            )
            self._was_empty = True
        elif self._was_empty:
            LOGGER.info("GeoDrops data is flowing again (%d device(s))", len(data))
            self._was_empty = False
        return data
