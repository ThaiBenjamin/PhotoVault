"""FastAPI entrypoint for the NL Search Agent.

Endpoints (all local, read-only):
  POST /api/search           -> run a natural-language photo search
  GET  /api/thumbnail/{id}   -> proxy an Immich thumbnail (keeps API key server-side)
  GET  /api/health           -> liveness + Immich/Ollama reachability

The Immich API key lives ONLY in this process. The browser never receives it;
thumbnails are streamed through this proxy and deep links open Immich directly.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .immich_client import DisallowedEndpointError, ImmichClient
from .parser import QueryParser
from .people import PeopleResolver
from .schemas import SearchRequest, SearchResponse
from .search import SearchService

settings = get_settings()
logging.basicConfig(level=settings.agent_log_level.upper())
log = logging.getLogger("photovault")


@asynccontextmanager
async def lifespan(app: FastAPI):
    immich = ImmichClient(settings)
    parser = QueryParser(settings)
    people = PeopleResolver(immich)
    app.state.immich = immich
    app.state.parser = parser
    app.state.search = SearchService(settings, parser, immich, people)
    log.info("PhotoVault agent ready (model=%s, immich=%s)",
             settings.ollama_model, settings.immich_api_url_clean)
    try:
        yield
    finally:
        await immich.aclose()
        await parser.aclose()


app = FastAPI(title="PhotoVault NL Search Agent", version="0.1.0", lifespan=lifespan)

# CORS is only needed for local dev when the UI runs on a different origin
# (e.g. Vite on :5173). In production the UI is served same-origin via nginx.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.post("/api/search", response_model=SearchResponse)
async def search(req: SearchRequest) -> SearchResponse:
    try:
        return await app.state.search.search(req.query)
    except DisallowedEndpointError as exc:
        # A mutating call was attempted/blocked — should never happen for reads.
        log.error("blocked endpoint: %s", exc)
        raise HTTPException(status_code=403, detail="Operation not permitted.") from exc
    except httpx.HTTPError as exc:
        log.error("immich/ollama error: %s", exc)
        raise HTTPException(status_code=502, detail="Upstream service error.") from exc


@app.get("/api/thumbnail/{asset_id}")
async def thumbnail(asset_id: str) -> Response:
    try:
        upstream = await app.state.immich.get_thumbnail(asset_id)
    except DisallowedEndpointError as exc:
        raise HTTPException(status_code=403, detail="Operation not permitted.") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=exc.response.status_code, detail="Thumbnail unavailable") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Upstream service error.") from exc
    return Response(
        content=upstream.content,
        media_type=upstream.headers.get("content-type", "image/jpeg"),
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.get("/api/health")
async def health() -> dict:
    immich_ok = await app.state.immich.ping()
    return {"status": "ok", "immich": immich_ok}
