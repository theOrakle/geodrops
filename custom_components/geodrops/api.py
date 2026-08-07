"""GeoDrops API Client.

Queries GeoDrops' public BigQuery table directly (GeoDrops has no HA
integration or REST API of their own; BigQuery is the interface they point
developers to). The BigQuery Python client is synchronous, so every call is
run in a thread via asyncio.to_thread.
"""
from __future__ import annotations

import asyncio
from typing import Any

from google.api_core.exceptions import Forbidden, GoogleAPIError, Unauthorized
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

    def _sync_query(self) -> list[dict[str, Any]]:
        """Run the latest-reading-per-device query. Blocking — call from a thread."""
        client = self._ensure_client()
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ArrayQueryParameter("serials", "STRING", self._device_serials),
            ]
        )
        query = f"""
            SELECT {", ".join(_SELECT_FIELDS)}
            FROM `{BIGQUERY_TABLE}`
            WHERE mfgSn IN UNNEST(@serials)
              AND createdAtOrigin > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {LOOKBACK_HOURS} HOUR)
            QUALIFY ROW_NUMBER() OVER (PARTITION BY mfgSn ORDER BY date DESC) = 1
        """
        try:
            rows = list(client.query(query, job_config=job_config).result())
        except (Forbidden, Unauthorized) as exception:
            raise GeoDropsApiClientAuthenticationError(
                f"BigQuery permission error: {exception}"
            ) from exception
        except GoogleAPIError as exception:
            raise GeoDropsApiClientCommunicationError(
                f"BigQuery query failed: {exception}"
            ) from exception
        return [dict(row.items()) for row in rows]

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
            LOGGER.warning(
                "No recent GeoDrops data returned for configured serials: %s",
                self._device_serials,
            )
        return data
