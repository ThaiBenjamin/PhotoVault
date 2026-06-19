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

## 3. Egress blocking (no internet for agent + Ollama)

Models download once; lock egress down afterward.

1. Bring everything up, finish indexing, and `ollama pull ${OLLAMA_MODEL}`.
2. Then cut internet for the backend. Simplest: recreate the shared network as
   **internal** so containers on it cannot reach the internet:

   ```bash
   docker compose down
   docker network rm photovault
   docker network create --internal photovault
   docker compose up -d
   ```

   (Immich keeps working offline; Ollama serves the already-pulled model.)

   Alternatively keep `photovault` normal and block egress at the host firewall
   for the agent/ollama container IPs.

### Prove there's no egress (acceptance criterion §11)

```bash
# Should FAIL / time out:
docker exec search-agent python -c "import urllib.request; urllib.request.urlopen('https://example.com', timeout=5)"
docker exec ollama wget -T 5 -q -O- https://example.com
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
