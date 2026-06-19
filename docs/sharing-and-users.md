# Sharing & multi-user

How multiple people use PhotoVault, why it's set up the way it is, and the hard
Immich constraints we verified on the live server.

## The requirement

A single shared pool where **every user can upload, view, download, and search
*every* photo**, but can **delete only the photos they uploaded**.

## What we proved about Immich (not assumptions — tested live)

1. **Search is owner-scoped.** A member of a shared album searching with the
   `albumIds` filter got **0** of the other members' photos. The `albumIds` filter
   only narrows *your own* assets that are in the album.
2. **Even the admin can't see other accounts' photos.** The admin key's search of
   its own 898 photos **excluded** a second user's uploaded asset, and the admin
   could not fetch that asset or its thumbnail (HTTP 400). "Admin" = manage users/
   settings/backups, **not** view/search everyone's content.

**Consequence:** "search the whole pool" and "delete-only-your-own" cannot *both*
come from vanilla Immich:
- Per-uploader delete needs **separate accounts** (Immich enforces delete by owner).
- Whole-pool search is trivial with **one account**, but with separate accounts
  search won't cross owners.

## The two models

### A. Single shared "vault" account — **ACTIVE**
Everyone logs into one non-admin account (`vault@photovault.local`). All photos
land in one library, so everyone uploads/views/searches **everything**
automatically, and the NL agent searches it as-is.

- ✅ True seamless pool; auto-backup; faces cluster across everyone; agent works unchanged.
- ⚠️ **No per-uploader delete** — anyone signed into the vault can delete any
  photo. Mitigated by **Trash (30-day recovery)** + backups. Best for a trusted
  group (e.g. family).

This is what's running. The agent uses the vault's read-only API key.

### B. Separate accounts + agent fan-out — **designed, not built**
Each person gets their own account (so delete-only-your-own is enforced). The
agent holds a **read-only key per user** and searches every account, merging
results; a shared album provides cross-user view/download.

- ✅ Meets all four requirements including per-uploader delete.
- ⚠️ Real build + ongoing **per-user key upkeep**; short indexing delay; **faces
  don't cross accounts** (person search only finds names a given account has named).

`git tag checkpoint-pre-sharing` marks the state before sharing work, so we can
build Model B cleanly when wanted.

## Using the active model (vault)

**Account everyone uses:**
- Email: `vault@photovault.local`
- Password: user-managed (ask the owner)
- Server URL on phones: `http://192.168.50.173:2283`

**Each person:**
1. Install the **Immich** app (iOS/Android).
2. Log into the vault account at the server URL above.
3. Enable **Backup** → their photos flow into the shared pool.
4. Search everything in the app, or in natural language at
   `http://192.168.50.173:8080`.

**Notes**
- You do **not** need individual user accounts in this model — everyone shares the
  vault login. Keep the separate **admin** account only for server administration.
- Your **admin** account cannot see vault photos (proven above). To browse/manage
  the pool, log in **as the vault account**.
- **Trash:** deletes are recoverable for 30 days (Immich → Trash, logged in as vault).

## LAN / remote access

- **Same Wi-Fi:** use `http://192.168.50.173:2283`. Windows Firewall must allow
  inbound on 2283/8080 — see `ops/firewall.md` (`ops/open-lan-ports.ps1`).
- **Away from home:** use **Tailscale** (no port forwarding) — see `ops/firewall.md`.
- The host laptop must be **awake with the stack running** for phones to connect;
  an always-on NAS removes that limitation.
