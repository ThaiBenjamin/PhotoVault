# PhotoVault — local AI photo-search NAS

Ask for your photos in plain English — *"photos of Ben at the beach last summer"* —
and get matches back from a private library. **No cloud, no third-party API, no
inbound exposure to the internet.** Inspired by AI NAS appliances, built entirely
from open-source parts you own and control.

> Local hosting shrinks the attack surface; it does **not** make anything
> unhackable. This build uses defense in depth (network isolation + container
> hardening + a scoped, read-only AI agent) so a single breach doesn't reach the
> photos. See `ops/`.

## How it works

[Immich](https://immich.app) does the vision work — face recognition, CLIP
semantic search, date/EXIF — and exposes a REST API. A thin **NL Search Agent**
(FastAPI) uses a **local LLM via Ollama** to translate an English question into
structured, **read-only** Immich API calls. The LLM only parses text to JSON; it
never sees photos, writes to disk, or touches the internet.

```
Browser ─▶ Search UI ─▶ NL Search Agent ─┬─▶ Ollama (parse query → JSON intent)
 (LAN/Tailscale)        (read-only key)   └─▶ Immich (faces + CLIP + dates) ─▶ photos (:ro)
```

See `CLAUDE.md` for the full spec and `docs/setup.md` to bring it up.

## Layout

```
docker-compose*.yml      Immich stack + agent/Ollama/UI stack (+ top-level include)
agent/                   FastAPI NL Search Agent (parser, dates, people, read-only Immich client)
ui/                      Minimal Vite + React search page
ops/                     firewall · sandbox · models · backup runbooks (the §6 security model)
docs/                    setup + search examples
```

## Quick start (development)

```bash
cp .env.example .env          # then edit: DB_PASSWORD, EXTERNAL_LIB_LOCATION, IMMICH_VERSION…
docker network create photovault

# Phase 1: Immich
docker compose -f docker-compose.immich.yml up -d
# → open http://localhost:2283, create admin, add the read-only external library,
#   let face/smart-search jobs run, and verify search in the UI first.

# Phase 3: agent + Ollama + UI (after creating a read-only Immich API key)
docker compose -f docker-compose.agent.yml up -d
docker exec -it ollama ollama pull qwen2.5:7b
# → open http://localhost:8080
```

Run the agent tests (all local, no services needed):

```bash
cd agent && python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]" && .venv/Scripts/python -m pytest -q
```

## Status

Scaffold complete and unit-tested (48 passing): NL parsing, deterministic date
resolution, fuzzy person resolution, the read-only endpoint allow-list, search
orchestration with fail-closed clarification, thumbnail-proxying API, and the UI.
**Not yet done on real hardware:** standing up Immich, ingesting a library, model
pull, and the Phase 5 lock-down. Follow `docs/setup.md`.

## Principles

Local & private · sandboxed (read-only AI agent, endpoint allow-list, no egress) ·
person + date + semantic search · pinned versions · originals mounted read-only.
No cloud SDKs, external embeddings, analytics, or telemetry — ever.
