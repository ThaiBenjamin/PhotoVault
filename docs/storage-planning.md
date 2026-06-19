# Storage planning — one drive for photos, one for backup

The goal: **all photos fit on a single drive**, with a second drive holding
backups. This is the simplest design that's still safe, and it's exactly what the
backup tooling (`ops/backup.ps1`) is built for. No pool, no RAID, no new OS
required — you can stay on the current Windows + Docker Desktop setup.

This doc covers: how big a drive you need, which drive to buy, how to move the
library onto it, and when (if ever) you'd outgrow the single-drive approach.

---

## 1. How much fits on one drive

Two things share the live drive math, but only one is large:

- **Originals** — your actual photos/videos. The big number.
- **Immich's generated files** — thumbnails + preview JPEGs. Budget **~15–20% on
  top** of originals.
- **Postgres** — stays on your **SSD**, *not* this drive (see §4). Tens of GB.

So usable photo capacity ≈ **drive size ÷ 1.18**. On a 24 TB drive that's
~20 TB of originals; on a 28 TB drive, ~23–24 TB.

What that holds depends entirely on *what* you store (video dominates if present):

| Mostly… | Avg size | ~Originals in 20 TB | ~Count |
|---|---|---|---|
| Phone JPEGs | 3–5 MB | 20 TB | ~4–6 million |
| Mirrorless/DSLR RAW | 25–40 MB | 20 TB | ~500k–800k |
| 4K video | 350 MB/min | 20 TB | ~950 hours |

Most family libraries are a mix and are **photo-count-bound, not size-bound** —
i.e., you'll have plenty of room. Video is what eats a drive; if you keep a lot of
4K video, size that first.

> Single biggest drives available (2026): ~**24 TB** mainstream, **26–32 TB** at
> the high end (HAMR/UltraSMR). If your library is bigger than one drive can hold,
> jump to §6 (pool).

---

## 2. Which drive to buy (this matters)

- **CMR, not SMR.** This is the one non-negotiable. **SMR** ("shingled") drives
  rewrite overlapping tracks and stall badly under sustained writes — terrible for
  ingesting a library and for the nightly backup mirror. Buy a **CMR**
  ("conventional") drive. NAS-class drives (WD Red **Plus/Pro**, Seagate IronWolf
  **Pro**, Exos, Toshiba N300) are CMR; many cheap "desktop"/portable drives are
  secretly SMR. Verify the exact model number against the maker's CMR/SMR list
  before buying.
- **Internal SATA, 7200 RPM, NAS-rated** for both the live and backup drive.
- **Avoid external USB for the *live* library and DB.** USB drives sleep, renumber,
  and disconnect — fine for an offline backup you plug in occasionally, risky for a
  drive Immich is actively reading/writing. If a drive must be external, keep it
  always-powered and never unplug it while the stack runs.
- **Buy the backup drive at least as large as the live drive.** Same size or
  bigger so a full mirror always fits.

Two identical CMR NAS drives — one live, one backup — is the sweet spot.

---

## 3. The layout

```
SSD  (your existing system/SSD)
  └─ ./postgres        Immich database  (DB_DATA_LOCATION — keep here, fast)
  └─ ./model-cache     CLIP/face models (small; fine on SSD)

Drive A  (big CMR HDD, e.g. D:)   ← all photos live here
  └─ D:\PhotoVault\library         (UPLOAD_LOCATION)

Drive B  (big CMR HDD, e.g. E:)   ← backups (ops\backup.ps1 -Dest E:\PhotoVaultBackup)
  └─ E:\PhotoVaultBackup\library   robocopy mirror of Drive A
  └─ E:\PhotoVaultBackup\db        nightly pg_dump
  └─ E:\PhotoVaultBackup\config    copy of .env
```

Keeping the **DB on the SSD** is deliberate: the database is small but latency-
sensitive; a spinning disk would make the whole UI feel sluggish. Photos are
large but accessed sequentially — perfect for an HDD.

---

## 4. Moving the library onto Drive A

1. Stop the stack:
   ```powershell
   docker compose -f docker-compose.agent.yml down
   docker compose -f docker-compose.immich.yml down
   ```
2. Create the folder on the new drive and move existing photos into it (skip the
   copy if you're starting fresh):
   ```powershell
   New-Item -ItemType Directory -Force D:\PhotoVault\library | Out-Null
   robocopy .\library D:\PhotoVault\library /MOVE /E /R:2 /W:5
   ```
3. Point `.env` at it (leave `DB_DATA_LOCATION` on the SSD):
   ```
   UPLOAD_LOCATION=D:/PhotoVault/library
   ```
4. Bring it back up and verify:
   ```powershell
   docker compose -f docker-compose.immich.yml up -d
   docker compose -f docker-compose.agent.yml up -d
   ```
   Open Immich, confirm your photos are all there. (See `docs/RUNBOOK.md`.)

---

## 5. Backups (already built)

Once Drive B is in, you're one command from protected — full guide in
`ops/backup.md`:

```powershell
# first backup:
powershell -ExecutionPolicy Bypass -File ops\backup.ps1 -Dest E:\PhotoVaultBackup
# nightly, automatic (elevated, once):
powershell -ExecutionPolicy Bypass -File ops\schedule-backup.ps1 -Dest E:\PhotoVaultBackup
```

With this design, a **dead live drive** costs you at most one day (restore from
Drive B per `ops\restore.ps1`). The remaining gap is **both drives in one
location** — a fire/theft/surge. Close it when ready with an occasional **3rd copy
off-site** (rotate an extra drive to another building, or an encrypted `restic`
copy). That's the "1" in 3-2-1.

> One-drive caveat to be clear about: the *live* copy has **no redundancy**. If the
> live drive dies mid-day you lose changes since the last backup, and you can't keep
> serving until you restore. For a home library that's a fine trade for simplicity.
> If you want the live copy itself to survive a disk failure with zero downtime,
> that's a pool — §6.

---

## 6. When you'd outgrow one drive (the pool / TrueNAS route)

Switch to a multi-drive pool only if **either** is true:

- your library no longer fits on the largest single drive, **or**
- you want the *live* copy to survive a disk failure with no downtime/data loss.

At that point the right shape is the production target from `CLAUDE.md`:

- **OS:** TrueNAS SCALE (or Ubuntu Server) on a dedicated box — off Docker Desktop,
  so photos aren't bind-mounted through WSL2.
- **Storage:** a **ZFS pool, RAIDZ2** (survives any 2 drives failing), photos on the
  pool, **Postgres on a separate SSD** (same principle as §3).
- **GPU:** your **RTX 5070 Ti** carries straight over for ML indexing.
- **Backups:** **ZFS snapshots + `syncoid` replication** to a second pool/off-site
  box, instead of robocopy — block-level, incremental, integrity-checked. Keep the
  `pg_dumpall` for a clean DB restore. (Outline already in `ops/backup.md`.)

Until you hit one of those two triggers, **one big CMR drive + one backup drive is
the right answer** — simpler, cheaper, and already fully supported here.

---

## TL;DR

- One **CMR** NAS HDD holds all photos (`UPLOAD_LOCATION` → that drive); a second,
  same-size-or-bigger CMR drive holds backups.
- **Keep Postgres on the SSD.** Budget ~18% drive overhead for thumbnails.
- Avoid **SMR** drives and avoid **USB** for the live library.
- The existing `ops\backup.ps1` / `schedule-backup.ps1` cover the backup loop.
- Move to a **ZFS pool / TrueNAS** only when the library outgrows one drive or you
  need the live copy itself to be fault-tolerant.
