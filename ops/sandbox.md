# Sandboxing — container hardening + the AI-agent sandbox (CLAUDE.md §6.2–§6.4)

Defense in depth. Even if one layer is breached, the photos and host stay safe.
Local hosting shrinks the attack surface; it does **not** make the system
unhackable — build to the standard below and never claim otherwise.

## 1. Container hardening (every service)

Applied in the compose files:

- `no-new-privileges:true` on all services.
- `cap_drop: [ALL]` where the service tolerates it (redis, search-agent).
- `read_only: true` root FS for the agent + redis, with `tmpfs` for scratch.
- Non-root user: the agent runs as `10001:10001` (see `agent/Dockerfile`).
- Pinned image tags (no `:latest`); resource limits (`mem_limit`) on every service.
- Photo library mounted **read-only** (`:ro`) — ingestion can never alter originals.

> Note: Immich's own containers don't all run rootless cleanly. Apply
> `no-new-privileges` + read-only library mount there; don't force `read_only`
> root FS on `immich-server` (it writes thumbnails/uploads). Harden what's safe,
> document the rest, and isolate the stack at the network/VM boundary.

> Valkey/Redis hardening gotcha (learned the hard way): `cap_drop: ALL` breaks the
> image entrypoint's `setpriv` (needs CAP_SETUID/SETGID). Fix = run as the
> `valkey`/`redis` user directly so it never drops privs. Also, under a read-only
> root FS Valkey can't persist and write-protects itself ("MISCONF"), blocking
> uploads — so we disable persistence (`--save "" --appendonly no`) + a writable
> `tmpfs /data`. It's a cache/queue, so no persistence is needed. See the compose.

## 2. The AI-agent sandbox (the part people forget — §6.3)

- **Read-only, search-scoped Immich key.** Create it in Immich
  (Account → API Keys) with the minimum permissions. Never an admin key.
- **Endpoint allow-list in code** (`agent/app/immich_client.py`): only
  search/people/asset-read endpoints are permitted; any write/delete/admin call
  raises `DisallowedEndpointError` before it leaves the process. Proven by
  `tests/test_immich_client.py`.
- **The LLM has no tools but typed functions.** It cannot run a shell, read the
  filesystem, or fetch arbitrary URLs. It only returns JSON intent.
- **No outbound internet** for `search-agent` and `ollama` (see egress below).

### Prove the agent can't write (acceptance criterion §11)

```bash
cd agent && pytest tests/test_immich_client.py -q
# test_request_blocks_mutation_before_network proves a DELETE is rejected
# *before* any network call — independent of the API key's scope.
```

## 3. Egress blocking (no internet for agent + Ollama) — IMPLEMENTED

Models download once; lock egress down afterward. **How it's wired here:** a
dedicated **`backend-isolated`** network created with `--internal` (no gateway to
the internet). `ollama` and `search-agent` attach to it **only**, so they have no
egress, while still reaching each other and `immich-server` (which is also on it)
by name. `immich-server` keeps egress via its other networks; the UI keeps its
published 8080 via the `photovault` edge network.

```bash
docker network create --internal backend-isolated   # one-time
# ollama + search-agent: networks: [backend-isolated]      (only)
# immich-server:         networks: [photovault, immich-db, backend-isolated]
# ui:                    networks: [photovault, backend-isolated]
```

Pull the Ollama model **before** isolating (`docker exec ollama ollama pull …`).

### Prove there's no egress (acceptance criterion §11)

```bash
# Both should report BLOCKED (no route to the internet):
docker exec search-agent python -c "import socket; s=socket.socket(); s.settimeout(5); print('OPEN(BAD)' if s.connect_ex(('1.1.1.1',443))==0 else 'BLOCKED(OK)')"
docker exec ollama bash -c "timeout 5 bash -c '</dev/tcp/1.1.1.1/443' 2>/dev/null && echo OPEN(BAD) || echo BLOCKED(OK)"
```

## 4. Outer boundary + dev sandbox (§6.4)

- **Production:** run the whole stack inside a dedicated VM (Proxmox) or a
  TrueNAS app sandbox so a container escape is still contained.
- **Development:** build/test inside a devcontainer or disposable VM, not the bare
  host. Mount only a **sample/copy** of the library (`EXTERNAL_LIB_LOCATION`),
  never the only copy of the photos.

## Verify originals are untouched (acceptance criterion §11)

```bash
# Before indexing:
find /srv/photos -type f -print0 | sort -z | xargs -0 sha256sum > /tmp/before.sha256
# After a full index:
find /srv/photos -type f -print0 | sort -z | xargs -0 sha256sum > /tmp/after.sha256
diff /tmp/before.sha256 /tmp/after.sha256 && echo "UNCHANGED ✅"
```
