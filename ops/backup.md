# Backups — 3-2-1 runbook (CLAUDE.md §11, Phase 6)

> **Status: DEFERRED until NAS hardware is acquired.** On the current laptop
> demo there is no production library to protect yet. When you move to real
> hardware (TrueNAS/Ubuntu), implement this runbook and record a tested restore
> in the table at the bottom — that's the final Definition-of-Done item.

**3-2-1:** 3 copies of the data, on 2 different media, with 1 off-site. A backup
you have never restored is a hope, not a backup — test the restore.

## What to back up

1. **The photo library** (your originals) — the irreplaceable part. If these live
   only on the NAS, they are not yet backed up.
2. **Postgres** (Immich's database: people names, face clusters, smart-search
   embeddings, albums). Losing it means re-indexing, not losing photos, but a DB
   backup saves hours.
3. **`.env`** and this repo (config). Store secrets in a password manager too.

You do **not** need to back up `model-cache/` or `ollama/` (re-downloadable).

## Postgres dump (Immich's documented method)

```bash
# Backup (run on the host):
docker exec -t immich-postgres pg_dumpall --clean --if-exists -U "$DB_USERNAME" \
  | gzip > "backup/immich-db-$(date +%F).sql.gz"
```

```bash
# Restore into a FRESH database volume (DB container up, Immich server stopped):
docker compose -f docker-compose.immich.yml stop immich-server
gunzip < backup/immich-db-YYYY-MM-DD.sql.gz \
  | docker exec -i immich-postgres psql -U "$DB_USERNAME" -d postgres
docker compose -f docker-compose.immich.yml start immich-server
```

## Photo library

- If on **ZFS**: snapshot + `zfs send | zfs recv` to a second pool / off-site box.
  Schedule snapshots (e.g. with `sanoid`/`syncoid`).
  ```bash
  zfs snapshot tank/photos@$(date +%F)
  syncoid tank/photos backup-host:tank/photos
  ```
- Otherwise: `rsync` / `restic` to an external drive (copy #2) and an off-site or
  encrypted-cloud target (copy #3). `restic` gives dedup + encryption:
  ```bash
  restic -r /mnt/usb-backup backup /srv/photos
  restic -r sftp:offsite:/photos backup /srv/photos
  ```
  (Encryption keeps the off-site copy private — consistent with the local-first goal.)

## Test the restore (acceptance criterion §11)

At least once, restore the DB dump into a throwaway Postgres and confirm Immich
comes up with people/albums intact; restore a sample of photos to a scratch path
and confirm checksums match. Record the date you last tested.

| Last restore test | Result |
|-------------------|--------|
| _none yet_        | _pending_ |
