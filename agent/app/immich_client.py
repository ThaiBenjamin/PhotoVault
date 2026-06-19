"""Thin, READ-ONLY wrapper over the Immich REST API.

Security model (CLAUDE.md §6.3): even though the agent should hold a read/search
scoped key, we do NOT rely on that alone. Every request passes through an
allow-list of (method, path) patterns covering search / people / asset reads
only. Anything that could mutate state is rejected *before* it leaves the
process, and a write attempt raises `DisallowedEndpointError`.

NOTE on API shapes (CLAUDE.md §5.2): endpoint paths and request/response fields
here follow Immich's documented API, but Immich evolves across releases. Treat
the generated OpenAPI client (agent/openapi/) as the source of truth and verify
against the version you pin before relying on these in production.
"""

from __future__ import annotations

import re
from typing import Any, Optional

import httpx

from .config import Settings

# --- Endpoint allow-list -----------------------------------------------------
# (HTTP method, compiled path regex). The path is matched against the request
# path WITHOUT the /api prefix and without query string. Search endpoints are
# POST but are reads (they take a JSON filter body), so they are explicitly
# allowed. Everything else — every PUT/PATCH/DELETE, and any POST not listed —
# is denied.
_ALLOWED: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("POST", re.compile(r"^/search/metadata/?$")),
    ("POST", re.compile(r"^/search/smart/?$")),
    ("GET", re.compile(r"^/people/?$")),
    ("GET", re.compile(r"^/people/[^/]+/?$")),
    ("GET", re.compile(r"^/assets/[^/]+/?$")),
    ("GET", re.compile(r"^/assets/[^/]+/thumbnail/?$")),
    ("GET", re.compile(r"^/server/(?:about|version|ping)/?$")),
)


class DisallowedEndpointError(RuntimeError):
    """Raised when a non-read/search call is attempted. Fail closed."""


def is_allowed(method: str, path: str) -> bool:
    """True only if (method, path) matches the read/search allow-list."""
    # Normalize: strip an optional /api prefix and any query string.
    clean = path.split("?", 1)[0]
    clean = re.sub(r"^/api(?=/)", "", clean)
    method = method.upper()
    return any(m == method and pat.match(clean) for m, pat in _ALLOWED)


class ImmichClient:
    """Async read-only Immich client. One instance per app, shares a pool."""

    def __init__(self, settings: Settings, client: Optional[httpx.AsyncClient] = None) -> None:
        self._settings = settings
        self._client = client or httpx.AsyncClient(
            base_url=settings.immich_api_url_clean,
            timeout=settings.immich_timeout_s,
        )
        # Apply auth headers to whichever client we use (including injected ones),
        # so the read-only API key is always sent.
        self._client.headers["x-api-key"] = settings.immich_api_key
        self._client.headers["Accept"] = "application/json"

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        if not is_allowed(method, path):
            raise DisallowedEndpointError(
                f"Refusing {method} {path}: not on the read/search allow-list."
            )
        resp = await self._client.request(method, path, **kwargs)
        resp.raise_for_status()
        return resp

    # --- People ---------------------------------------------------------------
    async def get_people(self) -> list[dict[str, Any]]:
        """Return all named/visible people. Immich: GET /people -> {people: [...]}"""
        resp = await self._request("GET", "/people", params={"withHidden": "false"})
        data = resp.json()
        return data.get("people", data) if isinstance(data, dict) else data

    # --- Search ---------------------------------------------------------------
    async def search_metadata(self, body: dict[str, Any]) -> dict[str, Any]:
        """Person/date/EXIF search. Immich: POST /search/metadata."""
        resp = await self._request("POST", "/search/metadata", json=body)
        return resp.json()

    async def search_smart(self, body: dict[str, Any]) -> dict[str, Any]:
        """CLIP semantic search. Immich: POST /search/smart (requires `query`)."""
        resp = await self._request("POST", "/search/smart", json=body)
        return resp.json()

    # --- Assets (reads) -------------------------------------------------------
    async def get_thumbnail(self, asset_id: str, size: str = "thumbnail") -> httpx.Response:
        """Stream an asset thumbnail (proxied to the browser by the agent)."""
        return await self._request(
            "GET", f"/assets/{asset_id}/thumbnail", params={"size": size}
        )

    async def ping(self) -> bool:
        try:
            await self._request("GET", "/server/ping")
            return True
        except (httpx.HTTPError, DisallowedEndpointError):
            return False
