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
#  - IMMICH_API_KEY: a read-only key (created later, in step 3)
#  - IMMICH_VERSION: a specific release (currently v2.7.5; verify image tags below)
#  - TZ, AGENT_HEMISPHERE
#  - EXTERNAL_LIB_LOCATION: only if indexing an existing on-disk library read-only;
#    not needed if everyone uploads via the app/UI.
docker network create photovault                    # shared edge/service network
docker network create --internal backend-isolated   # Phase-5 egress isolation (no internet)
```

> **Verify Immich image tags for your version.** The compose is pinned to **v2.7.5**
> (server/ML `:v2.7.5`, DB `ghcr.io/immich-app/postgres:14-vectorchord…`, redis =
> `valkey/valkey:9`). If you bump `IMMICH_VERSION`, open the official
> `docker-compose.yml` for that exact tag and re-confirm the **database** and
> **redis/valkey** images — they change across major releases (we migrated
> pgvecto.rs → VectorChord and redis → Valkey going 1.x → 2.x). CLAUDE.md §5.2.

## 1. Immich up (Phase 1)

```bash
docker compose -f docker-compose.immich.yml up -d
docker compose -f docker-compose.immich.yml logs -f immich-server
```

Open `http://<host>:2283` on the LAN, create the admin user.

## 2. Ingest + verify the core use cases (Phase 2)

1. Get photos in, either way:
   - **Upload via the app/UI** (what this deployment uses) — drag onto the web UI,
     or back up from the Immich mobile app; or
   - **External library** (read-only originals): **Administration → External
     Libraries**, add `/mnt/external` (the `:ro` mount).
   Then let face-recognition + smart-search jobs run (**Administration → Jobs**).
   Initial indexing is the heavy, one-time step.
2. **Manually verify in the Immich UI** before building the agent:
   - Name a person ("Ben") once, then find all their photos.
   - Filter by a date.
   - Smart-search "beach".

   If these work, the foundation is sound.

## 3. NL Search Agent (Phase 3)

1. Create a **read-only API key** in Immich (Account → API Keys). On v2.x the
   New API Key dialog has a **permissions** list — tick only `asset.read`,
   `asset.view`, `person.read`, `album.read`. Put the key in `.env` as
   `IMMICH_API_KEY`. (You can also mint one via the API; see `docs/PROJECT-LOG.md`.)
2. (Optional) snapshot the OpenAPI spec to verify client shapes. **Note:** v2.x
   does **not** serve `/api/spec-json` at runtime — pull it from GitHub for your
   pinned tag:
   ```bash
   curl -s https://raw.githubusercontent.com/immich-app/immich/${IMMICH_VERSION}/open-api/immich-openapi-specs.json \
     -o agent/openapi/immich.json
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

## 5. Harden & sandbox (Phase 5) — done in this deployment

- Ollama + search-agent are on the **`backend-isolated`** internal network only →
  no internet egress (proven). immich-server keeps egress via its other networks.
- Apply `ops/firewall.md` and `ops/sandbox.md` in full, then **re-test** search
  after lock-down. Pull the Ollama model *before* isolating.

## 6. Phone & multi-user access

- **LAN phones:** allow inbound 2283/8080 through the host firewall — on Windows
  run `ops/open-lan-ports.ps1` (elevated). Then use `http://<host-LAN-IP>:2283`.
- **Away from home:** Tailscale (no port forwarding) — `ops/firewall.md`.
- **Multiple users / shared pool:** see `docs/sharing-and-users.md` (this
  deployment uses a single shared **vault** account).

## 7. Backups (Phase 6)

Deferred until NAS hardware. Follow `ops/backup.md` and test a restore once you're
on real hardware.

## Common commands

See CLAUDE.md §10. Tail logs without leaving the box:
```bash
docker compose logs -f search-agent
```
