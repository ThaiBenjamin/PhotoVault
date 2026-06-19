# Firewall — default-deny (CLAUDE.md §6.1)

**Principle:** nothing inbound from the internet, ever. No port forwarding, no
UPnP. The system is reachable only on the LAN, ideally on a dedicated VLAN, and
remotely only via Tailscale (see below).

## Allowed inbound (LAN only)

| Port | Service | Who may reach it |
|------|---------|------------------|
| `2283/tcp` | Immich web UI / API | LAN (admin + manual verification) |
| `${UI_PORT}` (default `8080/tcp`) | PhotoVault search UI | LAN |
| `41641/udp` | Tailscale (WireGuard) | Internet (encrypted, device-authed) |

**Never published to host/LAN:** Postgres (5432), Valkey/Redis (6379), Ollama
(11434), the Immich ML container, and the search-agent API (reached only via the
UI proxy). These have no `ports:` entry in the compose files — keep it that way.

## Router

- **No port forwards. No DMZ. Disable UPnP.** Verify from outside with an external
  port scan: every port must read closed/filtered.
- Remote access is via Tailscale only — it makes **outbound** connections to the
  tailnet, so no inbound rule is required.

## Host firewall (Linux production, ufw example)

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing            # tighten later, see egress note
sudo ufw allow from 192.168.1.0/24 to any port 2283 proto tcp   # Immich UI
sudo ufw allow from 192.168.1.0/24 to any port 8080 proto tcp   # search UI
sudo ufw allow 41641/udp                                        # Tailscale
sudo ufw enable
```

Replace `192.168.1.0/24` with your NAS VLAN/subnet.

## Host firewall (Windows / Docker Desktop — current laptop deployment)

Docker Desktop publishes ports on the Windows host, but Windows Firewall blocks
inbound from other LAN devices by default, and a Wi-Fi marked **Public** is the
most restrictive. Phones on the same Wi-Fi need both fixed. Use the helper
(run **as Administrator** — it's idempotent):

```powershell
# ops/open-lan-ports.ps1 : marks the current Wi-Fi Private + opens 2283/8080
#                          inbound on the Private profile only.
powershell -ExecutionPolicy Bypass -File ops/open-lan-ports.ps1
```

Equivalent manual commands (elevated PowerShell):
```powershell
Set-NetConnectionProfile -Name "<your-WiFi-SSID>" -NetworkCategory Private
New-NetFirewallRule -DisplayName "PhotoVault Immich 2283" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 2283 -Profile Private
New-NetFirewallRule -DisplayName "PhotoVault UI 8080"    -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8080 -Profile Private
```

Opening on the **Private** profile only keeps the ports closed on untrusted
networks (cafés, etc.). If phones still can't connect, check router **AP/client
isolation** (common on guest SSIDs) or just use Tailscale.

## Egress (outbound) — locked down in Phase 5

The agent and Ollama have **no outbound internet** (CLAUDE.md §6.3). In this
deployment that's enforced by putting `ollama` and `search-agent` on the
**`backend-isolated`** internal Docker network only (see `ops/sandbox.md`). Note
the ordering: Ollama/ML need egress **once** to download models, so isolate only
**after** initial indexing + `ollama pull`.

The agent and Ollama must have **no outbound internet** (CLAUDE.md §6.3). Note the
ordering: Immich ML and Ollama need egress **once** to download models, so block
egress only **after** initial indexing + `ollama pull`. See `sandbox.md` for the
Docker-network switch and the egress test that proves it.

## Tailscale (remote access)

```bash
# On the NAS/host:
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --accept-routes
```

Access Immich/UI from your phone via the tailnet hostname (e.g.
`http://photovault:8080`). Optionally restrict with Tailscale ACLs so only your
devices can reach it. Still **no public ports**.
