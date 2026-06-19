# PhotoVault — Project Log & Current State

A running record of what was built and decided, plus the live configuration.
Newest section last. For the original design spec see `CLAUDE.md`; for the
multi-user/sharing decision see `docs/sharing-and-users.md`.

---

## Current state (authoritative)

**Stack:** Immich **v2.7.5** + Ollama (`qwen2.5:7b`) + FastAPI NL Search Agent +
Vite/React UI, all in Docker on a Windows 11 laptop (Docker Desktop, Linux engine).

**Services & images (pinned):**
| Service | Image |
|---|---|
| immich-server | `ghcr.io/immich-app/immich-server:v2.7.5` |
| immich-machine-learning | `ghcr.io/immich-app/immich-machine-learning:v2.7.5-cuda` (**GPU/CUDA**) |
| database | `ghcr.io/immich-app/postgres:14-vectorchord0.4.3-pgvectors0.2.0` (digest-pinned) |
| redis | `docker.io/valkey/valkey:9` (Valkey; persistence disabled, non-root, read-only FS) |
| ollama | `ollama/ollama:0.5.7` |
| search-agent | built from `agent/` (rootless, read-only FS, cap_drop ALL) |
| ui | built from `ui/` (nginx) |

**Networks (`docker network create` once):**
- `photovault` — shared edge/service bridge (immich-server, ui).
- `immich-db` — internal: Postgres, Valkey, ML, immich-server.
- `backend-isolated` — **internal (no internet)**: ollama, search-agent, immich-server, ui.
  This is the Phase-5 egress block: ollama + search-agent attach ONLY here, so
  they have no route to the internet. Create with `--internal`.

**Access:**
- Search UI: `http://localhost:8080` (LAN: `http://192.168.50.173:8080`)
- Immich: `http://localhost:2283` (LAN: `http://192.168.50.173:2283`)
- Host LAN IP: `192.168.50.173` (Wi-Fi `ogbtnet`, set to Private profile).

**Accounts (Immich):**
- `25bthai52@gmail.com` — **admin** (server administration only; photo library emptied).
- `vault@photovault.local` — **non-admin "Family Vault"** = the shared photo pool
  everyone logs into. Password is user-managed (not stored here).

**Sharing model (ACTIVE): single shared "vault" account.** Everyone logs into the
vault to upload/view/search one common pool. The agent searches the vault via its
read-only API key. Rationale + the proven Immich constraints are in
`docs/sharing-and-users.md`. The alternative (separate accounts + agent fan-out)
is designed but **not built**; `git tag checkpoint-pre-sharing` marks the state
before any sharing work.

**Secrets (git-ignored, in `.env`):** `DB_PASSWORD`, `IMMICH_API_KEY` (the vault's
read-only key, perms: `asset.read`, `asset.view`, `person.read`, `album.read`).
The vault account login password is held by the user, not in any file.

---

## Build timeline

### Phases 1–4 — core build (commit `e9701f7`)
- Scaffolded the full repo per `CLAUDE.md`: two compose stacks, the FastAPI agent
  (parser → deterministic dates → fuzzy people → read-only Immich client), the UI,
  `ops/` + `docs/` runbooks. **48 unit tests pass.**
- Brought up Immich (originally pinned **v1.124.2**), uploaded photos via the UI,
  let face + smart-search indexing run, verified person/date/semantic search.
- Wired the agent to a read-only Immich key; verified NL search end-to-end
  (person, date, semantic, combined) against the live OpenAPI spec.

**Fixes during bring-up:**
- **Redis crash-loop (exit 127):** `cap_drop: ALL` broke the entrypoint's
  `setpriv`. Fixed by running as the redis user directly.
- **Uploads failing (MISCONF):** Redis couldn't persist RDB → write-protected
  itself. Fixed by disabling persistence (`--save "" --appendonly no`) + a
  writable `tmpfs /data` (it's a cache/queue, no persistence needed).

### Phase 5 — hardening (commit `238b4a0`)
- Added the **`backend-isolated` internal network**; moved ollama + search-agent
  onto it only → **no internet egress** (proven: TCP to 1.1.1.1:443 blocked from
  both; NL search still works internally).
- Confirmed only UI (8080) and Immich (2283) are published; DB/Redis/ML/Ollama/
  agent are not LAN-reachable.
- Agent read-only enforced at two layers: endpoint allow-list in code (unit-tested
  `DisallowedEndpointError`) **and** a scoped key.

### GPU acceleration for Immich ML (enabled)
- Host has an **NVIDIA RTX 5070 Ti (16 GB, Blackwell/sm_120)**, driver 595; Docker
  Desktop already exposes the `nvidia` container runtime via WSL2 (no extra host
  toolkit needed).
- Switched `immich-machine-learning` to `ghcr.io/immich-app/immich-machine-learning:v2.7.5-cuda`
  and added a `deploy.resources.reservations.devices` GPU reservation in
  `docker-compose.immich.yml`. **Verified live:** GPU visible inside the container
  (`nvidia-smi` shows the 5070 Ti with the preloaded CLIP model resident) and ML
  logs `Setting execution providers to ['CUDAExecutionProvider', 'CPUExecutionProvider']`.
  End-to-end semantic search returns HTTP 200. The benign `Memcpy nodes` perf
  warning aside, Blackwell works on the prebuilt CUDA image.
- **Ollama stays on CPU on purpose** — it only does light JSON parsing; warm ~3s.
  Known papercut: the first search after a restart can 504 at the UI proxy while
  Ollama cold-loads its 5.5 GB model; retry once warm. Revert-to-CPU steps for ML
  are in `ops/models.md`.

### Phase 6 — backups: **tooling implemented** (two-drive, awaiting drives)
- Plan confirmed with the user: **Drive A = live photos** (`UPLOAD_LOCATION` points
  at it), **Drive B = backup** copies. A *backup* (point-in-time copy), not RAID/
  mirror — survives a dead drive **and** deletion/corruption/ransomware.
- Implemented Windows/Docker-Desktop scripts that read paths/creds from `.env`:
  - `ops/backup.ps1` — `pg_dumpall` (consistent; dumped inside the container and
    `docker cp`-ed out to avoid PowerShell stream mangling) + `robocopy /MIR` of the
    library + copy of `.env`; prunes DB dumps older than `-KeepDays` (default 30).
  - `ops/restore.ps1` — restores DB (`-DbDump`) and/or library (`-LibrarySrc`);
    DESTRUCTIVE, gated behind `-Confirm`.
  - `ops/schedule-backup.ps1` — registers a nightly Scheduled Task (elevated).
- `ops/backup.md` rewritten as the live Windows runbook with an "I just added the
  drives" quick start. **Still pending:** point at real drives + run the first
  backup + record a tested restore (the final §11 Definition-of-Done item).
- Guidance captured: keep `DB_DATA_LOCATION` on the SSD (not the big HDD); prefer
  internal SATA/NVMe over external USB for the live library/DB; two drives in one
  box is still one location → add a 3rd off-site copy for true 3-2-1.

### Immich 1.124.2 → 2.7.5 upgrade (commit `033b71c`)
- The Immich **2.x mobile app refuses 1.x servers** ("app major version not
  compatible"). Upgraded across a major version, which also changed the DB engine
  (**pgvecto.rs → VectorChord**) and **redis → Valkey**.
- Done as a **clean reinstall** (DB + managed `./library` wiped — only throwaway
  test data existed). Re-created admin, re-uploaded, re-indexed.
- Re-verified the agent's client endpoints against the **v2.7.5 OpenAPI spec** —
  unchanged, no code edits needed.
- Gotcha logged: a DB wipe invalidates the API key **and** browser session tokens
  → "Invalid user token" / spurious "no album.read access"; fix is log out/in.

### LAN phone access (commit `033b71c`)
- Phones couldn't reach the server: Windows Firewall blocked inbound, and the
  Wi-Fi was on the **Public** profile.
- Fix: set the home Wi-Fi to **Private** + inbound allow rules for TCP **2283** and
  **8080** on the Private profile. Helper script: `ops/open-lan-ports.ps1`
  (run elevated; idempotent).

### Multi-user / sharing investigation & decision
- Requirement: a single shared pool where everyone uploads/views/searches
  everything, but can **delete only their own** uploads.
- **Proven on the live server (not assumed):**
  - A shared-album member's search returns **0** of other members' photos
    (`albumIds` only narrows your *own* assets). → Search is owner-scoped.
  - The **admin key's** search of 898 of its own photos **excluded** a 2nd user's
    uploaded asset; admin also can't GET another user's asset/thumbnail (HTTP 400).
    → Even admin cannot see/search other accounts' photo content.
- Conclusion: "search the whole pool" + "delete-only-your-own" cannot both come
  from vanilla Immich. Chosen: **single shared vault account** (simple, true pool;
  Trash = 30-day recovery softens shared-delete). Fan-out alternative deferred.

### Cleanup
- Created the non-admin **`vault`** account; minted its read-only key; pointed the
  agent at it; verified pooled NL search returns vault uploads.
- Verified **Trash enabled** (30 days).
- Deleted the empty leftover account **`BenjaminPhone`** (`25bthai7777@…`).
- **Emptied the admin account's photo library** (798 assets deleted; admin now
  shows 0 images/videos). Vault pool untouched. (Verify/empty admin Trash in the
  UI if you want the space back / to confirm recoverability.)

---

## How to operate (quick reference)

```bash
# Start (Docker Desktop running):
docker network create photovault                    # if missing
docker network create --internal backend-isolated   # if missing
docker network create immich-db                      # (created by compose; ok)
docker compose -f docker-compose.immich.yml up -d
docker compose -f docker-compose.agent.yml up -d

# Stop (keeps data):
docker compose -f docker-compose.agent.yml down
docker compose -f docker-compose.immich.yml down

# Logs / tests:
docker compose logs -f search-agent
cd agent && .venv/Scripts/python -m pytest -q
```

- First NL query after the stack is idle may need one retry while Ollama loads the
  model into RAM (warm for 30 min).
- Adding photos: log into the **vault** account in the Immich app, enable Backup.
- If you rotate the vault **API key**, update `IMMICH_API_KEY` in `.env` and
  `docker compose -f docker-compose.agent.yml up -d search-agent`.

## Troubleshooting

**Search "loads forever" / semantic search times out.** Most likely the ML
worker is wedged (it stops answering even its own `/ping`, so immich-server logs
`Machine learning request … failed for all URLs`). Fix:
```powershell
docker restart immich-machine-learning
# verify: docker exec immich-machine-learning python3 -c "import urllib.request; print(urllib.request.urlopen('http://localhost:3003/ping',timeout=5).read())"
```
Mitigations now in place (this is a CPU-only box): the ML container **preloads the
CLIP text encoder at startup** and keeps models warm
(`MACHINE_LEARNING_PRELOAD__CLIP__TEXTUAL`, `MACHINE_LEARNING_MODEL_TTL=86400` in
`docker-compose.immich.yml`); the agent uses generous timeouts
(`OLLAMA_TIMEOUT_S=120`, `IMMICH_TIMEOUT_S=60`) so a cold model load on the first
query doesn't fail. Typical warm latency: date/person ~3s, semantic ~3s cold /
<1s warm; the very first NL query after a full restart can take longer while
Ollama loads the 5.5GB model into RAM.

**"Invalid user token" / spurious "no album.read access" in the web UI.** A stale
browser session (e.g. after a DB change). Log out and back in.
