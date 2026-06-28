# 📸 PhotoVault — local AI photo-search NAS

![Immich](https://img.shields.io/badge/Immich-v2.7.5-4250AF)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![Ollama](https://img.shields.io/badge/Ollama-qwen2.5%3A7b-000000?logo=ollama&logoColor=white)
![React](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=black)
![Local-first](https://img.shields.io/badge/Local--first-No%20Cloud-2ea44f)
![Tests](https://img.shields.io/badge/tests-48%20passing-success)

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

**Docs:** `CLAUDE.md` (original spec) · `docs/setup.md` (bring-up) ·
`docs/RUNBOOK.md` (start/stop/recover — every command) ·
`docs/PROJECT-LOG.md` (everything done + current state) ·
`docs/sharing-and-users.md` (multi-user model) ·
`docs/storage-planning.md` (drive sizing: one drive for photos + one for backup).

## Layout

```
docker-compose*.yml      Immich stack + agent/Ollama/UI stack (+ top-level include)
agent/                   FastAPI NL Search Agent (parser, dates, people, read-only Immich client)
ui/                      Minimal Vite + React search page
ops/                     firewall · sandbox · models · backup runbook + scripts (backup/restore/schedule) + open-lan-ports.ps1
docs/                    setup · search examples · PROJECT-LOG · sharing-and-users
```

## Quick start

```bash
cp .env.example .env          # then edit: DB_PASSWORD, IMMICH_API_KEY, TZ…
docker network create photovault
docker network create --internal backend-isolated   # Phase-5 egress isolation

# Immich (server + ML + VectorChord Postgres + Valkey)
docker compose -f docker-compose.immich.yml up -d
# → http://localhost:2283, create admin, upload photos, let Jobs index them

# Agent + Ollama + UI (after putting a read-only Immich API key in .env)
docker compose -f docker-compose.agent.yml up -d
docker exec -it ollama ollama pull qwen2.5:7b
# → http://localhost:8080
```

Run the agent tests (all local, no services needed):

```bash
cd agent && python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]" && .venv/Scripts/python -m pytest -q
```

## Status

**Running** on a Windows desktop (Docker Desktop): Immich **v2.7.5** with
**GPU-accelerated ML** (NVIDIA RTX 5070 Ti, CUDA image), Ollama `qwen2.5:7b`
(CPU — light JSON parsing), the NL agent, and the UI. Phases 1–5 complete (NL search verified
person/date/semantic/combined; agent + Ollama egress-blocked; read-only key proven
at key + code layers). **Multi-user:** running the single shared **vault** account
model (everyone uploads/searches one pool); per-uploader-delete fan-out model is
designed but not built. **Phase 6 backups:** two-drive backup tooling implemented
(`ops/backup.ps1` · `restore.ps1` · `schedule-backup.ps1`, see `ops/backup.md`) —
ready to point at drives; a restore test is still pending. Full history in
`docs/PROJECT-LOG.md`. 48 unit tests pass.

## Principles

Local & private · sandboxed (read-only AI agent, endpoint allow-list, no egress) ·
person + date + semantic search · pinned versions · originals mounted read-only.
No cloud SDKs, external embeddings, analytics, or telemetry — ever.
