# PhotoVault — a local AI photo-search NAS

Ask for your photos in plain English — *"photos of Ben at the beach last summer"* — and
get them back from a private library. No cloud, no third-party API, no inbound exposure
to the internet.

## Why

My dad once spent months labeling faces in our family photos so he could find them later.
It barely worked. Cloud photo services are genuinely good at finding a picture by what's
in it, but the price is that your whole library lives on someone else's hardware behind a
subscription, and the model doing the looking isn't one you run.

This started as a question about whether the good version of that feature is reproducible
from open-source parts on a machine in my own house — not as a toy, but as something the
people I live with would actually use from their phones, without knowing or caring what's
running underneath.

One caveat worth stating plainly: local hosting shrinks the attack surface, it does not
make anything unhackable. This build leans on defense in depth — network isolation,
container hardening, and a scoped read-only agent — so a single breach doesn't reach the
photos. See `ops/`.

## How it works

[Immich](https://immich.app) does the vision work. It clusters faces, computes CLIP
embeddings for semantic search, reads EXIF for dates and places, and exposes all of it
through a REST API. Rebuilding any of that would have been the wrong project.

So the part I wrote is deliberately thin: a FastAPI agent whose only job is turning an
English question into structured, read-only Immich API calls. A 7B model under Ollama
parses the sentence into people, a date phrase, and a semantic query, and the agent
resolves those into the same filters the Immich UI already exposes.

The model is a parser, not an oracle. It never sees a photo, never writes to disk, and has
no route to the internet — which is what keeps it cheap enough to run on CPU and safe
enough to sit next to a read-only key.

```
Browser ─▶ Search UI ─▶ NL Search Agent ─┬─▶ Ollama (parse query → JSON intent)
 (LAN/Tailscale)        (read-only key)   └─▶ Immich (faces + CLIP + dates) ─▶ photos (:ro)
```

Day to day nobody touches a terminal. Everyone installs the Immich app, signs into the
shared account, turns on backup, and their camera roll flows into the pool.

## Layout

```
docker-compose*.yml   Immich stack + agent/Ollama/UI stack
agent/                FastAPI NL Search Agent (parser, dates, people, read-only client)
ui/                   Minimal Vite + React search page
ops/                  Firewall, sandbox, models, backup scripts
docs/                 setup · RUNBOOK · PROJECT-LOG · sharing-and-users · storage-planning
```

`docs/RUNBOOK.md` has every start/stop/recover command. `docs/PROJECT-LOG.md` has the
full history and current state.

## Quick start

```bash
cp .env.example .env          # set DB_PASSWORD, IMMICH_API_KEY, TZ
docker network create photovault
docker network create --internal backend-isolated   # egress isolation

# Immich: server + ML + VectorChord Postgres + Valkey
docker compose -f docker-compose.immich.yml up -d
# → http://localhost:2283 — create an admin, upload photos, let Jobs index them

# Agent + Ollama + UI (needs a read-only Immich API key in .env)
docker compose -f docker-compose.agent.yml up -d
docker exec -it ollama ollama pull qwen2.5:7b
# → http://localhost:8080
```

The agent tests are all local and need no running services:

```bash
cd agent && python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]" && .venv/Scripts/python -m pytest -q
```

## Where it stands

Running on a Windows desktop under Docker Desktop: Immich v2.7.5 with GPU-accelerated ML
(RTX 5070 Ti, CUDA image), Ollama running `qwen2.5:7b` on CPU for the JSON parsing, plus
the agent and UI. Natural-language search is verified across person, date, semantic, and
combined queries. The agent and Ollama are egress-blocked, and the read-only key is proven
at both the key and code layers. 48 unit tests pass.

Multi-user runs on a single shared vault account — everyone uploads into one pool and can
search all of it. A per-uploader-delete model is designed but not built. Anyone signed in
can delete any photo, including one they didn't upload; thirty-day trash and the backup
tooling cover the accident case, but it's a trust assumption rather than an enforced
boundary. Fine for a family, wrong for anything wider.

Two-drive backup tooling is implemented (`ops/backup.ps1`, `restore.ps1`,
`schedule-backup.ps1`) and ready to point at drives. A restore test is still pending.

## Principles

Local and private. Sandboxed: a read-only AI agent, an endpoint allow-list, no egress.
Person, date, and semantic search. Pinned image versions. Originals mounted read-only into
every container that reads them. No cloud SDKs, external embedding services, analytics, or
telemetry — ever.
