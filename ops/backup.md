# Backups — 3-2-1 runbook (CLAUDE.md §11, Phase 6)

**3-2-1:** 3 copies of the data, on 2 different media, with 1 off-site. A backup
you have never restored is a hope, not a backup — **test the restore** (last
section).

This build runs on Windows + Docker Desktop. The scripts in this folder make
backups onto a **second drive** the correct way and read all paths/credentials
from `.env`, so you only tell them *where* to write.

- `ops\backup.ps1` — make a backup (DB dump + library mirror + `.env`).
- `ops\restore.ps1` — restore the DB and/or the library.
- `ops\schedule-backup.ps1` — register a nightly Scheduled Task.

---

## Two-drive design (what you're building)

- **Drive A — live photos.** `UPLOAD_LOCATION` in `.env` points here (e.g.
  `D:/PhotoVault/library`). This is what Immich reads/writes.
- **Drive B — backup.** `ops\backup.ps1 -Dest E:\PhotoVaultBackup` copies onto it.

This is a **backup**, not a mirror/RAID. That's deliberate: a point-in-time copy
protects against a *dead drive* **and** against deletion / corruption / ransomware
(a bad change on A doesn't instantly destroy B). RAID-1 only survives hardware
failure — a delete propagates to both halves immediately. For irreplaceable photos,
backup beats mirror.

> ⚠️ Two drives **in one desktop** is still one location — a fire, theft, or surge
> can take both. That's the "1 off-site" in 3-2-1. When ready, periodically rotate
> a 3rd copy elsewhere (an external drive kept off-site, or an **encrypted** cloud
> copy via `restic` — encryption keeps it consistent with the local-first goal).

---

## "I just added the drives" — quick start

1. **Put photos on Drive A.** Pick a path (e.g. `D:\PhotoVault\library`), then set
   it in `.env` and recreate Immich so it uses the new location:
   ```powershell
   # in .env:  UPLOAD_LOCATION=D:/PhotoVault/library    (keep DB_DATA_LOCATION on your SSD)
   docker compose -f docker-compose.immich.yml up -d
   ```
   (If you have existing photos to move, copy the old `.\library\*` into the new
   folder *before* bringing the stack up.)

2. **Make the first backup to Drive B:**
   ```powershell
   powershell -ExecutionPolicy Bypass -File ops\backup.ps1 -Dest E:\PhotoVaultBackup
   ```

3. **Automate it nightly** (run elevated, once):
   ```powershell
   powershell -ExecutionPolicy Bypass -File ops\schedule-backup.ps1 -Dest E:\PhotoVaultBackup
   ```

4. **Test a restore at least once** (see the last section) and record the date.

Change the drive letters/paths to match your machine. That's the whole loop.

---

## What gets backed up (and what doesn't)

| Item | How | Why |
|---|---|---|
| **Photos** (`UPLOAD_LOCATION`) | `robocopy /MIR` mirror | The irreplaceable originals + thumbnails. |
| **Postgres** | `pg_dumpall` logical dump | People names, face clusters, smart-search embeddings, albums. |
| **`.env`** | file copy | DB password + API key — you can't restore without it. |
| `model-cache/`, `ollama/` | *skipped* | Re-downloadable models; no need to back up. |

⚠️ **Never back up Postgres by file-copying the live `.\postgres` directory** — a
copy of a running database is inconsistent and won't restore. Always use the dump
(`ops\backup.ps1` does this for you). The dump runs *inside* the container and is
`docker cp`-ed out, which also avoids PowerShell mangling the `.sql` stream.

---

## Backup — manual run

```powershell
# Default: keep 30 days of DB dumps.
powershell -ExecutionPolicy Bypass -File ops\backup.ps1 -Dest E:\PhotoVaultBackup
# Keep 60 days:
powershell -ExecutionPolicy Bypass -File ops\backup.ps1 -Dest E:\PhotoVaultBackup -KeepDays 60
```

Layout it produces on Drive B:
```
E:\PhotoVaultBackup\
  db\immich-db-YYYY-MM-DD_HHMMSS.sql   (timestamped dumps, oldest pruned)
  library\                              (mirror of your photos)
  config\.env-YYYY-MM-DD_HHMMSS         (secret-bearing — keep the drive secure)
  backup-log-YYYY-MM.txt                (monthly log)
```

---

## Restore (DESTRUCTIVE — requires `-Confirm`)

```powershell
# Database only (Immich server is stopped, DB replaced, server restarted):
powershell -ExecutionPolicy Bypass -File ops\restore.ps1 `
  -DbDump E:\PhotoVaultBackup\db\immich-db-2026-06-19_023000.sql -Confirm

# Photos only:
powershell -ExecutionPolicy Bypass -File ops\restore.ps1 `
  -LibrarySrc E:\PhotoVaultBackup\library -Confirm

# Both at once:
powershell -ExecutionPolicy Bypass -File ops\restore.ps1 `
  -DbDump E:\...\immich-db-...sql -LibrarySrc E:\PhotoVaultBackup\library -Confirm
```

After a DB restore the web UI may show "Invalid user token" — that's a stale
browser session; log out and back in.

---

## Production note (TrueNAS / ZFS, when you graduate off the laptop)

On ZFS, prefer snapshots + replication over file copies:
```bash
zfs snapshot tank/photos@$(date +%F)
syncoid tank/photos backup-host:tank/photos     # off-site replication
```
Still take the Postgres `pg_dumpall` for a clean, engine-independent DB restore.

---

## Test the restore (acceptance criterion §11)

At least once, restore the DB dump and confirm Immich comes up with people/albums
intact, and restore a sample of photos and confirm they open. Record it here.

| Last restore test | Result |
|-------------------|--------|
| _none yet_        | _pending — run after first real backup_ |
