# PhotoVault — Runbook (start, stop, recover)

Every command to run the stack, from a cold boot to a full from-zero rebuild.
Commands are **PowerShell** (the host shell), run from the project root:

```powershell
cd C:\Users\bthai\Projects\LocalNas
```

Quick map of what's where:
- **Search UI:** http://localhost:8080  (phones: `http://192.168.50.173:8080`)
- **Immich:** http://localhost:2283  (phones: `http://192.168.50.173:2283`)
- **Photo account everyone logs into:** `vault@photovault.local`
- Compose files: `docker-compose.immich.yml` (Immich) · `docker-compose.agent.yml` (Ollama+agent+UI)

---

## 0. Prerequisites (once per machine)

1. **Docker Desktop** installed and **running** (whale icon steady, Linux engine).
   Verify the daemon is up:
   ```powershell
   docker info --format '{{.ServerVersion}} | {{.OSType}}'
   ```
   If that errors, start Docker Desktop and wait ~1 minute:
   ```powershell
   Start-Process "C:\Program Files\Docker\Docker\Docker Desktop.exe"
   ```
2. A `.env` file exists in the project root (holds `DB_PASSWORD`, `IMMICH_API_KEY`,
   etc.). If missing, see §4 (from-zero). It is git-ignored — never commit it.

---

## 1. Everyday start (normal case)

The containers have `restart: unless-stopped`, so after a reboot or Docker
restart **they come back on their own**. Usually you just:

```powershell
docker ps
```

You should see 7 containers: `immich-server`, `immich-machine-learning`,
`immich-postgres`, `immich-redis`, `ollama`, `search-agent`, `photovault-ui`.

If they're **not** running (you stopped them, or they didn't auto-start), bring
them up:

```powershell
# Networks must exist first (harmless if they already do — ignore "already exists")
docker network create photovault
docker network create --internal backend-isolated

# Start Immich, then the agent stack
docker compose -f docker-compose.immich.yml up -d
docker compose -f docker-compose.agent.yml up -d
```

Wait ~30–60s, then confirm health (§3). **The first search after a fresh start
can take up to ~2 min** while Ollama loads its 5.5 GB model into RAM — that's
normal; subsequent searches are ~3s.

---

## 2. Stop

Stops containers but **keeps all data** (photos, database, models):

```powershell
docker compose -f docker-compose.agent.yml down
docker compose -f docker-compose.immich.yml down
```

To stop just one service without removing it:
```powershell
docker compose -f docker-compose.agent.yml stop search-agent
```

---

## 3. Status & health checks

```powershell
# What's running + health state
docker ps --format '{{.Names}} | {{.Status}}'

# Immich API alive?
Invoke-WebRequest -UseBasicParsing http://localhost:2283/api/server/ping | Select-Object -ExpandProperty Content
# -> {"res":"pong"}

# Agent alive + can reach Immich?
Invoke-WebRequest -UseBasicParsing http://localhost:8080/api/health | Select-Object -ExpandProperty Content
# -> {"status":"ok","immich":true}

# Run a real search from the command line
$body = @{ query = "outdoor pictures" } | ConvertTo-Json
(Invoke-WebRequest -UseBasicParsing http://localhost:8080/api/search -Method POST -ContentType 'application/json' -Body $body -TimeoutSec 120).Content

# Is the Ollama model loaded?
docker exec ollama ollama ps

# Is Immich ML using the GPU? (should list the RTX card + CUDAExecutionProvider)
docker exec immich-machine-learning nvidia-smi --query-gpu=name,memory.used --format=csv
docker logs immich-machine-learning --tail 40 | Select-String CUDAExecutionProvider
```

---

## 4. From zero — full first-time / disaster-recovery bring-up

Use this on a new machine, or to rebuild everything. **This sequence assumes an
empty library** (you'll re-create the admin and upload photos).

> ⚠️ If `./postgres` or `./library` already exist with data you care about, do NOT
> run the "wipe" step — skip to "Start the stack".

```powershell
cd C:\Users\bthai\Projects\LocalNas

# 4.1 Make sure Docker is running
docker info --format '{{.ServerVersion}}'

# 4.2 Create the .env from the template, then EDIT it
Copy-Item .env.example .env
#   In .env set at least:
#     DB_PASSWORD   = a long alphanumeric password (no symbols)
#     IMMICH_VERSION= v2.7.5   (or the version you intend to run)
#     TZ            = America/Los_Angeles
#     IMMICH_API_KEY= leave the placeholder for now; you set it in 4.7

# 4.3 (Only for a clean slate) wipe old data volumes
#   docker compose -f docker-compose.immich.yml down
#   Remove-Item -Recurse -Force .\postgres, .\library

# 4.4 Create the Docker networks
docker network create photovault
docker network create --internal backend-isolated

# 4.5 Start Immich (pulls images on first run — several GB)
docker compose -f docker-compose.immich.yml up -d
docker compose -f docker-compose.immich.yml logs -f immich-server   # Ctrl+C when "Immich Server is listening"
```

```text
# 4.6 In a browser: http://localhost:2283
#   - Create the ADMIN account (first user = admin).
#   - Create the non-admin shared account "vault@photovault.local"
#     (Administration -> Users -> Create User), or reuse it if it exists.
#   - Log into the vault account on phones (Immich app) and upload photos,
#     OR upload via the web UI. Then let Administration -> Jobs finish indexing.
```

```powershell
# 4.7 Create a READ-ONLY API key for the agent
#   Log into Immich AS THE VAULT account -> Account Settings -> API Keys ->
#   New API Key -> tick ONLY: asset.read, asset.view, person.read, album.read.
#   Copy the key and put it in .env:  IMMICH_API_KEY=<the key>

# 4.8 Start the agent stack (Ollama + agent + UI)
docker compose -f docker-compose.agent.yml up -d

# 4.9 Pull the language model (REQUIRED before isolating egress)
#   NOTE: ollama is on the internal 'backend-isolated' network and has NO internet.
#   To pull, temporarily give it internet, pull, then put it back:
docker network connect photovault ollama
docker exec ollama ollama pull qwen2.5:7b
docker network disconnect photovault ollama
#   (Or pull once before creating the isolation network.)

# 4.10 Verify (see §3). Open http://localhost:8080 and search.
```

---

## 5. Common operations

**Apply a changed `.env` / new API key** (recreates the agent with new env):
```powershell
docker compose -f docker-compose.agent.yml up -d search-agent
```

**Recreate after editing a compose file:**
```powershell
docker compose -f docker-compose.immich.yml up -d   # re-applies changed services
```

**Update Immich version** (edit `IMMICH_VERSION` in `.env`, verify image tags per
`docs/setup.md`, then):
```powershell
docker compose -f docker-compose.immich.yml pull
docker compose -f docker-compose.immich.yml up -d
```

**Open ports to LAN phones** (Windows firewall, run elevated — once):
```powershell
powershell -ExecutionPolicy Bypass -File ops\open-lan-ports.ps1
```

**Back up to a second drive** (DB dump + photo mirror + `.env`; full guide in
`ops/backup.md`):
```powershell
powershell -ExecutionPolicy Bypass -File ops\backup.ps1 -Dest E:\PhotoVaultBackup
# automate nightly (elevated, once):
powershell -ExecutionPolicy Bypass -File ops\schedule-backup.ps1 -Dest E:\PhotoVaultBackup
```

---

## 6. Logs

```powershell
docker compose -f docker-compose.agent.yml logs -f search-agent      # the NL agent
docker compose -f docker-compose.immich.yml logs -f immich-server    # Immich API
docker logs immich-machine-learning --tail 30                        # CLIP / ML
docker logs ollama --tail 30                                         # model server
```

---

## 7. Troubleshooting

**Search "loads forever" / semantic search hangs.** The ML worker is wedged
(it stops answering its own health check). Fix:
```powershell
docker restart immich-machine-learning
# verify it answers again:
docker exec immich-machine-learning python3 -c "import urllib.request; print(urllib.request.urlopen('http://localhost:3003/ping',timeout=5).read())"
```

**First query after a restart is slow / times out once.** Ollama is loading the
5.5 GB model into RAM. Wait and try again; it stays warm for 30 min.

**Web UI shows "Invalid user token" or "no album.read access".** Stale browser
session. Log out and back in (or use a private window).

**Phone can't reach the server.** Run `ops\open-lan-ports.ps1` (elevated), make
sure the phone is on the same Wi-Fi (`192.168.50.x`), and check the router isn't
isolating clients (guest networks). See `ops/firewall.md`.

**A container keeps restarting.** Check its logs (§6). Redis/Valkey and the agent
are hardened (read-only FS, dropped caps) — if you changed those, see the notes in
`docker-compose.immich.yml` / `ops/sandbox.md`.

---

## 8. Accounts & access (reference)

| Thing | Value |
|---|---|
| Search UI | http://localhost:8080 · `http://192.168.50.173:8080` |
| Immich | http://localhost:2283 · `http://192.168.50.173:2283` |
| Shared photo account (everyone) | `vault@photovault.local` |
| Admin account (server admin only) | `25bthai52@gmail.com` |
| Host LAN IP | `192.168.50.173` |

Photos live in the **vault** account — log into it on phones to upload/search.
The admin account is only for server administration and **cannot** see vault
photos. Full background in `docs/PROJECT-LOG.md` and `docs/sharing-and-users.md`.

---

## 9. Full teardown (careful — deletes data)

```powershell
# Stop + remove containers (keeps data on disk):
docker compose -f docker-compose.agent.yml down
docker compose -f docker-compose.immich.yml down

# DESTRUCTIVE: also delete photos, database, and models from disk:
#   Remove-Item -Recurse -Force .\postgres, .\library, .\model-cache, .\ollama
```
