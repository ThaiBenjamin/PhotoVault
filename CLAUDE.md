# CLAUDE.md — Local AI Photo-Search NAS ("PhotoVault")

> Context file for Claude Code. Read this fully before writing any code.
> This project is a **local-first, sandboxed** photo NAS with a natural-language
> AI search layer. Inspired by the UGREEN AI NAS (iDX6011 Pro) but built entirely
> from open-source parts that the user owns and controls.
>
> **This is the original design spec. For what was actually built and the live
> configuration (Immich version, networks, accounts, deviations), see
> `docs/PROJECT-LOG.md`; for the multi-user model see `docs/sharing-and-users.md`.**

---

## 1. What we are building

A self-hosted system where the user can ask, in plain English:

- "find pictures of ben"
- "find pictures from June 2024"
- "photos of ben at the beach last summer"
- "show me pictures from Lake Tahoe with the dog"

…and get back the matching photos from a private library — with **no cloud, no
third-party API, and no inbound exposure to the internet.**

The headline requirements, in priority order:

1. **Local & private.** Everything runs on hardware the user controls. No photo,
   embedding, or query ever leaves the box. No external API calls at inference time.
2. **Sandboxed.** Hardened, isolated, least-privilege. The AI layer can *read and
   search* the library but cannot delete, modify, or exfiltrate it. (See §6.)
3. **Natural-language search by person and date** (the two must-have query types),
   plus semantic/object search as a strong bonus.
4. **Fast.** Sub-second-to-few-seconds search over tens of thousands of photos.

### A note on "can't be hacked"

Local hosting dramatically *shrinks the attack surface* — there is no public
endpoint to scan, no shared cloud tenant, no vendor breach to worry about. But
"local" is not the same as "unhackable." The spec below uses **defense in depth**
(network isolation + container hardening + a scoped read-only AI agent) so that
even if one layer is breached, the photos and the system stay protected. Build to
that standard; do not claim or assume invulnerability anywhere in code or docs.

---

## 2. Key architectural insight (read this before designing anything)

**Immich already does ~80% of the job.** It ships with:

- **Facial recognition** — clusters faces; the user names a person once ("Ben"),
  and every photo of that person becomes queryable.
- **CLIP-based smart/semantic search** — "beach", "dog", "birthday cake" work out
  of the box against image embeddings, fully locally.
- **Date / metadata search** — EXIF dates, GPS, camera, etc.
- A documented **REST API + OpenAPI spec + TypeScript SDK**.

So we do **not** rebuild search from scratch. We build a thin **NL Search Agent**
that uses a **local LLM (via Ollama)** to translate a plain-English question into
structured Immich API calls, then returns the results. The LLM does *parsing and
orchestration*, not image understanding — Immich's ML does the vision work.

```
 ┌─────────────────────────────────────────────────────────────────────┐
 │  User (browser / mobile, on LAN or via Tailscale VPN only)          │
 └───────────────┬─────────────────────────────────────────────────────┘
                 │  "photos of ben at the beach last summer"
                 ▼
 ┌─────────────────────────────────────────────────────────────────────┐
 │  NL Search Agent  (FastAPI orchestrator + chat UI)                   │
 │   1. Ollama parses query → {person, dateRange, semanticQuery, ...}   │
 │   2. Resolve "ben" → Immich personId (GET /people)                   │
 │   3. Call Immich search API with structured params                  │
 │   4. Return thumbnails + deep links                                  │
 │   ⚠ Holds a READ-ONLY, scoped Immich API key. No internet egress.    │
 └───────────────┬─────────────────────────────┬───────────────────────┘
                 │                             │
                 ▼                             ▼
        ┌─────────────────┐          ┌──────────────────────────────┐
        │  Ollama (local) │          │  Immich  (the photo brain)   │
        │  LLM for parsing│          │  • Postgres (pgvecto.rs)     │
        │  + tool calling │          │  • Redis                     │
        └─────────────────┘          │  • immich-server (API/UI)    │
                                      │  • immich-machine-learning   │
                                      │    (faces + CLIP)            │
                                      └───────────────┬──────────────┘
                                                      ▼
                                      ┌──────────────────────────────┐
                                      │  Photo storage (ZFS / disk)  │
                                      │  read-only external library  │
                                      └──────────────────────────────┘
```

---

## 3. Tech stack

| Layer | Tool | Why |
|---|---|---|
| Host OS (production) | **TrueNAS SCALE** (or Ubuntu Server 24.04) | ZFS, snapshots, Docker. TrueNAS has a built-in Immich app. |
| Host OS (laptop demo) | macOS / Ubuntu + Docker Desktop | Run the whole stack to prototype before buying NAS hardware. |
| Container runtime | **Docker + Docker Compose** | All services containerized. |
| Photo management + vision AI | **Immich** | Faces, CLIP semantic search, date/EXIF, REST API. The core. |
| Local LLM server | **Ollama** | Runs the NL-parsing model locally; OpenAI-compatible API. |
| NL Search Agent | **Python 3.12 + FastAPI** | Orchestrates query → Immich calls. |
| Agent tool framework | **Plain tool loop**, optionally **Smolagents** | Start hand-rolled for clarity; graduate to Smolagents. |
| Chat / search UI | Minimal React (Vite) **or** Open WebUI | A search box + results grid. Keep it simple. |
| Remote access (optional) | **Tailscale** (WireGuard) | Encrypted private access. **No port forwarding, ever.** |
| Reverse proxy (internal) | Caddy or Nginx Proxy Manager | TLS on the LAN, clean hostnames. |
| Secrets | Docker secrets / `.env` (git-ignored) | Never commit keys. |

**Do not add** cloud SDKs, external embedding APIs, analytics, or telemetry.
If a dependency phones home, it doesn't belong here.

---

## 4. Repository structure

```
photovault/
├── CLAUDE.md                     ← this file
├── docker-compose.yml            ← top-level orchestration
├── docker-compose.immich.yml     ← Immich stack (pinned to a release tag)
├── docker-compose.agent.yml      ← Ollama + NL Search Agent + UI
├── .env.example                  ← documented; real .env is git-ignored
├── .gitignore
├── agent/                        ← the NL Search Agent
│   ├── app/
│   │   ├── main.py               ← FastAPI entrypoint
│   │   ├── parser.py             ← Ollama prompt + structured-intent parsing
│   │   ├── immich_client.py      ← thin wrapper over Immich OpenAPI (read-only)
│   │   ├── people.py             ← name → personId resolution + cache
│   │   ├── dates.py              ← natural date parsing ("last summer" → range)
│   │   └── schemas.py            ← pydantic models for query intent
│   ├── tests/
│   ├── Dockerfile
│   └── pyproject.toml
├── ui/                           ← minimal search UI (Vite + React)
├── ops/
│   ├── firewall.md               ← default-deny rules, allowed ports
│   ├── sandbox.md                ← container hardening + VLAN/VM notes
│   ├── backup.md                 ← 3-2-1 backup runbook
│   └── models.md                 ← which Ollama model per RAM tier, and why
└── docs/
    ├── setup.md                  ← step-by-step bring-up
    └── search-examples.md        ← test queries + expected behavior
```

---

## 5. The NL Search Agent (the "local AI") — concrete spec

### 5.1 Flow

1. Receive `{ "query": "photos of ben at the beach last summer" }`.
2. Send to Ollama with a **strict system prompt** + tool/JSON schema. Model returns
   **only** structured JSON, e.g.:
   ```json
   {
     "people": ["ben"],
     "date_range": { "from": "2024-06-01", "to": "2024-09-01" },
     "semantic_query": "beach",
     "location": null
   }
   ```
3. Resolve names → person IDs via Immich's people endpoint (fuzzy-match + a local
   alias map in `people.py`, cached). If a name is ambiguous or unknown, ask the
   user to disambiguate rather than guessing.
4. Translate `date_range` from natural language (`dates.py`): "last summer",
   "June 2024", "this date" → concrete `from`/`to` ISO timestamps.
5. Call Immich search with the structured params. Prefer Immich's **smart search**
   when `semantic_query` is present; fall back to **metadata search** for pure
   person/date queries. Combine person + date + semantic filters server-side where
   the API supports it; otherwise intersect result sets client-side.
6. Return a results payload: thumbnail URLs, asset IDs, capture dates, and deep
   links into Immich. Render as a grid in the UI.

### 5.2 Critical implementation rules

- **Verify the API against the live OpenAPI spec / generated SDK.** Immich's
  endpoints evolve across releases — do **not** hardcode endpoint shapes from
  memory. Generate a client from `https://<immich-host>:2283/api/spec-json`
  (pin the Immich version) and use that. Treat the generated client as the source
  of truth for request/response shapes.
- The agent uses **one Immich API key with read/search scope only** (see §6.4).
  If Immich's key scoping can't fully restrict it, enforce an **allow-list of
  endpoints** in `immich_client.py` and reject anything that mutates state.
- The LLM **never** sees raw photos or writes to disk. It only sees the text query
  and returns JSON. Image understanding stays inside Immich's ML container.
- **Fail closed:** if parsing is low-confidence, return "I'm not sure what you
  meant — did you mean a person, a date, or a place?" instead of a broad query.
- Log queries locally (for debugging) but **never** log to any external service.

### 5.3 Model selection (Ollama) — by available RAM

Pick a tool-use-capable model; parsing is light, so smaller is fine:

| System RAM | Suggested model | Notes |
|---|---|---|
| 8 GB | `qwen2.5:3b` or `llama3.2:3b` | Adequate for JSON intent parsing. |
| 16 GB | `qwen2.5:7b` | Recommended default. Strong, reliable JSON/tool output. |
| 32 GB+ | `qwen2.5:14b` | Headroom; marginal benefit for this task. |

Quantize to `Q4_K_M` (the standard sweet spot). Keep a deterministic temperature
(≈0.1) so intent parsing is stable. Document the choice in `ops/models.md`.

> Honest tradeoff (consistent with how local agents behave): small local models
> are great at this *narrow, structured* parsing task but weak at long multi-step
> reasoning. Keep the agent's job tightly scoped to "NL → JSON → API call" and the
> reliability stays high.

---

## 6. Sandboxing & security model (a headline requirement — do not cut corners)

Implement **all four layers.** Treat them as the definition of "sandboxed."

### 6.1 Network isolation
- **Default-deny firewall.** No inbound from the internet. No port forwarding on
  the router. Document exact allowed ports in `ops/firewall.md`.
- Reachable only from the **LAN**, ideally on a **dedicated VLAN** for the NAS.
- Remote access (if wanted) **only** via **Tailscale/WireGuard** — encrypted,
  device-authenticated, no exposed ports.
- Immich, Ollama, and the agent communicate over an **internal Docker network**;
  only the UI/reverse proxy is reachable from the LAN. Postgres, Redis, Ollama,
  and the ML container are **never** published to the host/LAN.

### 6.2 Container hardening (every service)
- Run as a **non-root user**; drop all Linux capabilities, add back only what's
  needed (`cap_drop: [ALL]`).
- `read_only: true` root filesystem where possible; explicit `tmpfs` for scratch.
- `no-new-privileges:true` security opt.
- Mount the photo library **read-only** (`:ro`) into Immich as an external
  library, so ingestion can never alter or delete originals.
- Pin image tags to specific versions (no `:latest`). Document the versions.
- Resource limits (`mem_limit`, `cpus`) so no container can starve the host.

### 6.3 The AI agent sandbox (this is the part most people forget)
- The agent gets a **read-only, search-scoped Immich token** — never an admin key.
- Endpoint **allow-list** in code: search, people, asset-thumbnail, metadata reads
  only. Any write/delete/admin call is rejected before it's sent.
- **No outbound internet** for the agent or Ollama containers (block egress at the
  Docker network / firewall). They only talk to each other and to Immich.
- The LLM cannot execute shell, read the filesystem, or call arbitrary URLs — its
  only "tools" are the typed functions in `immich_client.py`.

### 6.4 Outer boundary + dev sandbox
- **Production:** consider running the whole stack inside a dedicated **VM**
  (e.g., on Proxmox) or a TrueNAS jail/app sandbox, so a container escape is still
  contained.
- **Development:** build and run everything inside a **devcontainer or disposable
  VM**, not on the user's bare host. Claude Code should treat the host as
  off-limits — all build/test happens in the sandboxed dev environment, and the
  real photo library is mounted read-only (or a small sample set is used) during
  development. Never point the dev stack at the only copy of the photos.

---

## 7. Hardware & ML acceleration

- **Minimum for Immich:** ~6 GB RAM, 2 CPU cores. **Recommended:** 16 GB+ RAM,
  4+ cores for snappy ML.
- **GPU is optional but big for face/CLIP processing.** Immich supports
  hardware-accelerated ML (NVIDIA CUDA, Intel OpenVINO, ARM-NN). If an NVIDIA GPU
  is present, enable the CUDA ML image and pass the GPU into the container;
  otherwise the CPU image works, just slower on initial indexing.
- Initial indexing of a large library is the heavy moment (one-time). Steady-state
  search is light. Plan disk for ZFS with at least one parity drive (RAIDZ) plus a
  separate OS/SSD for containers and the Postgres data.
- Keep the Postgres `DB_DATA_LOCATION` on **local disk, not a network share**
  (Immich requirement).

---

## 8. Environment variables (`.env.example`)

Document every variable; never commit the real `.env`.

```
# --- Storage ---
UPLOAD_LOCATION=./library                 # Immich-managed uploads
EXTERNAL_LIB_LOCATION=/srv/photos         # existing library, mounted :ro
DB_DATA_LOCATION=./postgres               # local disk only

# --- Immich ---
IMMICH_VERSION=<pin-a-release>            # do NOT use 'latest'
DB_PASSWORD=<A-Za-z0-9 only, generated>   # pwgen -s 40 1
TZ=America/Los_Angeles

# --- Ollama / Agent ---
OLLAMA_MODEL=qwen2.5:7b
OLLAMA_BASE_URL=http://ollama:11434
IMMICH_API_URL=http://immich-server:2283/api
IMMICH_API_KEY=<read-only search-scoped key>
AGENT_LOG_LEVEL=info
```

---

## 9. Build phases (incremental — do not skip ahead)

> Get value at each step before moving on. Don't build the agent until search
> works manually in Immich.

**Phase 0 — Dev sandbox.** Stand up the devcontainer/VM. Confirm the host is
isolated and the photo library is read-only / sampled.

**Phase 1 — Immich up.** Bring up Immich via Docker Compose (pinned version).
Create admin user. Reach the UI on `:2283` over LAN only.

**Phase 2 — Ingest + verify the core use cases.** Mount the library read-only as
an external library. Let face + smart-search jobs run. **Manually verify in the
Immich UI** that you can: (a) name "Ben" and find all his photos, (b) filter by a
date, (c) search "beach". If this works, the foundation is sound.

**Phase 3 — NL Search Agent.** Build the FastAPI agent + Ollama parsing. Wire the
read-only Immich client. Get "find pictures of ben" and "find pictures from June
2024" returning correct results end-to-end.

**Phase 4 — UI.** Minimal search box + results grid with thumbnails and deep links.

**Phase 5 — Harden & sandbox.** Apply §6 in full: firewall default-deny, VLAN,
container hardening, scoped token + endpoint allow-list, egress blocking,
Tailscale for remote. Re-test that everything still works *after* locking down.

**Phase 6 — Backups.** 3-2-1 backup of the library + Postgres. Test a restore.

---

## 10. Common commands

```bash
# Bring up Immich only
docker compose -f docker-compose.immich.yml up -d

# Bring up the agent + Ollama + UI
docker compose -f docker-compose.agent.yml up -d

# Pull the parsing model
docker exec -it ollama ollama pull qwen2.5:7b

# Regenerate the Immich API client from the live spec (pin the version!)
curl -s http://localhost:2283/api/spec-json -o agent/openapi/immich.json
# then run your generator against that file

# Run agent tests
cd agent && pytest

# Tail logs without leaving the box
docker compose logs -f search-agent
```

---

## 11. Definition of done (acceptance criteria)

The build is "done" when **all** of these pass on the sandboxed system:

- [ ] "find pictures of ben" → returns Ben's photos; unknown name → asks to clarify.
- [ ] "find pictures from June 2024" → returns only that date range.
- [ ] "photos of ben at the beach last summer" → person + date + semantic combine.
- [ ] No service except the UI/reverse proxy is reachable from the LAN.
- [ ] Router has **no** port forwards; remote access works only via Tailscale.
- [ ] The agent's Immich token cannot delete or modify a single photo (prove it:
      a write call from the agent's client is rejected).
- [ ] Agent + Ollama containers have **no** outbound internet (prove it: an egress
      call fails).
- [ ] Original photos are mounted read-only and are byte-for-byte unchanged after
      a full index.
- [ ] A backup restore has been tested at least once.

---

## 12. Guardrails for the build agent (Claude Code) — do / don't

**Do**
- Keep everything local and offline at inference time.
- Verify Immich API shapes against the generated OpenAPI client, not memory.
- Pin all image versions; document them.
- Treat the photo library as precious and read-only during development.
- Ask the user before any destructive op or before widening network exposure.

**Don't**
- Don't add cloud APIs, external embeddings, telemetry, or analytics.
- Don't publish Postgres, Redis, Ollama, or the ML container to the host/LAN.
- Don't give the agent an admin/write Immich key.
- Don't enable any internet-facing port or UPnP/port-forwarding.
- Don't claim the system is "unhackable" — it's hardened and isolated, not magic.
- Don't run the dev/build stack on the bare host or against the only photo copy.

---

## 13. Open decisions to confirm with the user

These are sensible defaults; confirm or override before Phase 1:

1. **Host platform:** TrueNAS SCALE (production) vs. plain Ubuntu+Docker vs. start
   on a laptop demo first. *(Default: laptop demo → graduate to TrueNAS.)*
2. **Hardware / GPU:** existing machine? any NVIDIA GPU for accelerated ML?
   *(Default: CPU ML, 16 GB RAM assumed.)*
3. **Library size & location:** roughly how many photos, and where do they live now?
4. **Remote access:** LAN-only, or Tailscale for phone access away from home?
   *(Default: Tailscale, no port forwarding.)*
5. **Sandbox strength:** containers-only, or full VLAN + VM isolation?
   *(Default: full — VLAN + hardened containers + scoped read-only agent.)*
6. **UI:** minimal custom React search page, or reuse Open WebUI? *(Default: minimal custom.)*
