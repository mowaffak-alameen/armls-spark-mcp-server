from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from urllib.parse import quote

import httpx

from .config import Settings


class SparkBackend(Protocol):
    """Small interface shared by live and mock Spark clients."""

    async def get(self, path: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Return a Spark-shaped JSON payload."""
        ...

    async def aclose(self) -> None:
        """Close any underlying resources."""
        ...


class SparkApiError(RuntimeError):
    """Raised when Spark API returns an unsuccessful response."""

    def __init__(
        self, message: str, *, status_code: int | None = None, payload: Any = None
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


class SparkClient:
    """Minimal async client for Spark API authentication and signed requests.

    Spark API auth flow:
    1. Sign the API key and create a session at /v1/session.
    2. Use the returned AuthToken in subsequent signed requests.
    3. Refresh when the token is expired or the API returns HTTP 401.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = httpx.AsyncClient(
            timeout=settings.spark_timeout_seconds,
            headers={"User-Agent": "armls-spark-mcp/0.1"},
        )
        self._auth_token: str | None = None
        self._expires_at: datetime | None = None
        self._auth_lock = asyncio.Lock()

    async def aclose(self) -> None:
        await self._client.aclose()

    def service_path(self, path: str) -> str:
        path = path.strip("/")
        return f"/{self.settings.api_version}/{path}"

    def endpoint_url(self, path: str) -> str:
        return f"{self.settings.base_url}{self.service_path(path)}"

    @staticmethod
    def _md5_hex(value: str) -> str:
        return hashlib.md5(value.encode("utf-8")).hexdigest()  # noqa: S324 - Spark API requires MD5 signatures.

    def session_signature(self) -> str:
        # Spark docs: MD5([secret]ApiKey[key])
        return self._md5_hex(f"{self.settings.api_secret}ApiKey{self.settings.api_key}")

    def request_signature(
        self,
        *,
        service_path: str,
        params: Mapping[str, Any],
        body: str | None = None,
    ) -> str:
        """Build Spark API request signature.

        Params must include AuthToken and must not include ApiSig. Spark sorts all request
        parameters alphabetically by name and then by value. Values should be unescaped
        logical values, not URL-encoded strings.
        """
        signature = (
            f"{self.settings.api_secret}ApiKey{self.settings.api_key}ServicePath{service_path}"
        )
        sortable_items: list[tuple[str, str]] = []
        for key, raw_value in params.items():
            if key == "ApiSig" or raw_value is None:
                continue
            if isinstance(raw_value, (list, tuple, set)):
                for value in raw_value:
                    sortable_items.append((key, str(value)))
            else:
                sortable_items.append((key, str(raw_value)))

        for key, value in sorted(sortable_items, key=lambda item: (item[0], item[1])):
            signature += f"{key}{value}"

        if body:
            signature += body
        return self._md5_hex(signature)

    async def authenticate(self, *, force: bool = False) -> str:
        async with self._auth_lock:
            if (
                not force
                and self._auth_token
                and self._expires_at
                and datetime.now(UTC) < self._expires_at - timedelta(minutes=5)
            ):
                return self._auth_token

            params = {"ApiKey": self.settings.api_key, "ApiSig": self.session_signature()}
            response = await self._client.post(
                self.endpoint_url("session"),
                params=params,
                content=b"",
            )
            payload = self._parse_response(response)
            results = payload.get("D", payload).get("Results") or []
            if not results or "AuthToken" not in results[0]:
                raise SparkApiError(
                    "Spark authentication succeeded but AuthToken was missing", payload=payload
                )

            token = str(results[0]["AuthToken"])
            expires = results[0].get("Expires")
            self._auth_token = token
            self._expires_at = (
                self._parse_spark_datetime(expires)
                if expires
                else datetime.now(UTC) + timedelta(hours=1)
            )
            return token

    async def get(self, path: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        return await self._request("GET", path, params=params)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        retry_on_auth_error: bool = True,
    ) -> dict[str, Any]:
        token = await self.authenticate()
        service_path = self.service_path(path)
        request_params = dict(params or {})
        request_params["AuthToken"] = token
        body = None if json_body is None else self._stable_json(json_body)
        request_params["ApiSig"] = self.request_signature(
            service_path=service_path,
            params=request_params,
            body=body,
        )

        url = f"{self.settings.base_url}{service_path}"
        response = await self._client.request(method, url, params=request_params, content=body)

        if response.status_code == 401 and retry_on_auth_error:
            self._auth_token = None
            self._expires_at = None
            await self.authenticate(force=True)
            return await self._request(
                method,
                path,
                params=params,
                json_body=json_body,
                retry_on_auth_error=False,
            )

        payload = self._parse_response(response)
        success = payload.get("D", payload).get("Success")
        if success is False:
            message = payload.get("D", payload).get("Message") or "Spark API returned Success=false"
            raise SparkApiError(message, status_code=response.status_code, payload=payload)
        return payload

    @staticmethod
    def _parse_response(response: httpx.Response) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise SparkApiError(
                f"Spark API returned non-JSON response: HTTP {response.status_code}",
                status_code=response.status_code,
                payload=response.text[:500],
            ) from exc

        if response.is_error:
            message = (
                payload.get("D", payload).get("Message") if isinstance(payload, dict) else None
            )
            raise SparkApiError(
                message or f"Spark API HTTP error {response.status_code}",
                status_code=response.status_code,
                payload=payload,
            )
        if not isinstance(payload, dict):
            raise SparkApiError("Spark API returned unexpected JSON payload", payload=payload)
        return payload

    @staticmethod
    def _parse_spark_datetime(value: str) -> datetime:
        # Spark examples use ISO timestamps with offsets, e.g. 2010-10-30T15:49:01-05:00.
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)

    @staticmethod
    def _stable_json(payload: dict[str, Any]) -> str:
        # Keep request body deterministic if POST/PUT support is added later.
        import json

        return json.dumps(payload, separators=(",", ":"), sort_keys=True)


def encode_query_value(value: str) -> str:
    """Percent-encode helper for documentation/debug output, not used in signing."""
    return quote(value, safe="")
