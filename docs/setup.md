# Setup — bring-up, step by step

Follow the phases in CLAUDE.md §9. Don't skip ahead: get value at each step
before moving on. Build/run inside a devcontainer or VM, not the bare host, and
point `EXTERNAL_LIB_LOCATION` at a **sample/copy** of your photos during dev.

## Prerequisites

- Docker + Docker Compose v2.
- ~16 GB RAM recommended (8 GB minimum). Optional NVIDIA GPU for faster indexing.
- The photo library you want to search (a copy/sample for development).

## 0. Configure

```bash
cp .env.example .env
# Edit .env:
#  - DB_PASSWORD: pwgen -s 40 1   (A-Za-z0-9 only)
#  - EXTERNAL_LIB_LOCATION: path to your (sample) library
#  - IMMICH_VERSION: pin a specific release (verify image tags, see below)
#  - TZ, AGENT_HEMISPHERE
docker network create photovault     # shared network used by both stacks
```

> **Verify Immich image tags.** Open the official `docker-compose.yml` for the
> exact `IMMICH_VERSION` you pinned and confirm the `immich-server`,
> `immich-machine-learning`, `redis`, and `database` image tags match. Immich's
> services drift across releases (CLAUDE.md §5.2). Adjust `docker-compose.immich.yml`
> if needed.

## 1. Immich up (Phase 1)

```bash
docker compose -f docker-compose.immich.yml up -d
docker compose -f docker-compose.immich.yml logs -f immich-server
```

Open `http://<host>:2283` on the LAN, create the admin user.

## 2. Ingest + verify the core use cases (Phase 2)

1. In Immich: **Administration → External Libraries**, add `/mnt/external`
   (the read-only mount). Let face-recognition + smart-search jobs run
   (**Administration → Jobs**). Initial indexing is the heavy, one-time step.
2. **Manually verify in the Immich UI** before building the agent:
   - Name a person ("Ben") once, then find all their photos.
   - Filter by a date.
   - Smart-search "beach".

   If these work, the foundation is sound.

## 3. NL Search Agent (Phase 3)

1. Create a **read-only, search-scoped API key** in Immich
   (Account → API Keys). Put it in `.env` as `IMMICH_API_KEY`.
2. (Optional but recommended) snapshot the OpenAPI spec and treat a generated
   client as the source of truth for API shapes:
   ```bash
   curl -s http://localhost:2283/api/spec-json -o agent/openapi/immich.json
   ```
3. Bring up Ollama + agent + UI, then pull the model:
   ```bash
   docker compose -f docker-compose.agent.yml up -d
   docker exec -it ollama ollama pull qwen2.5:7b
   ```
4. Smoke-test the agent directly:
   ```bash
   curl -s localhost:8080/api/health
   curl -s -X POST localhost:8080/api/search \
     -H 'content-type: application/json' \
     -d '{"query":"find pictures of ben"}' | jq
   ```

### Run the agent locally without Docker (dev)

```bash
cd agent
python -m venv .venv && . .venv/Scripts/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest -q                                          # 48 tests, all local
uvicorn app.main:app --reload --port 8000          # needs Ollama + Immich reachable
```

## 4. UI (Phase 4)

The `ui` container serves the search page on `http://<host>:${UI_PORT}` (8080)
and proxies `/api` to the agent. For UI dev with hot reload:

```bash
cd ui && npm install && npm run dev      # http://localhost:5173, proxies /api -> :8000
```

## 5. Harden & sandbox (Phase 5)

Apply `ops/firewall.md` and `ops/sandbox.md` in full, then **re-test** that
search still works after lock-down. Block egress only *after* model downloads.

## 6. Backups (Phase 6)

Follow `ops/backup.md` and test a restore once.

## Common commands

See CLAUDE.md §10. Tail logs without leaving the box:
```bash
docker compose logs -f search-agent
```
