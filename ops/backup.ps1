# =============================================================================
# PhotoVault - backup script (Windows / Docker Desktop)
# -----------------------------------------------------------------------------
# Makes a consistent backup of everything irreplaceable, onto a SECOND drive:
#   1. Postgres  -> a timestamped logical dump (pg_dumpall, the correct/safe way;
#      NOT a file-copy of the live ./postgres dir, which would be corrupt).
#   2. library/  -> robocopy mirror of your photos + thumbnails (UPLOAD_LOCATION).
#   3. .env      -> the one secret-bearing config file (DB password + API key).
#
# It reads paths/credentials from .env, so you only tell it WHERE to back up.
# Re-runnable: robocopy copies only changed files; old DB dumps are pruned.
#
# USAGE (after you add the backup drive):
#   powershell -ExecutionPolicy Bypass -File ops\backup.ps1 -Dest E:\PhotoVaultBackup
#   # keep 60 days of DB dumps instead of 30:
#   powershell -ExecutionPolicy Bypass -File ops\backup.ps1 -Dest E:\PhotoVaultBackup -KeepDays 60
#
# To run nightly automatically, see ops\schedule-backup.ps1.
# =============================================================================
[CmdletBinding()]
param(
    # Root folder on your BACKUP drive (Drive B). Change the letter to match.
    [string]$Dest = 'E:\PhotoVaultBackup',
    # How many days of Postgres dumps to keep before pruning the oldest.
    [int]$KeepDays = 30
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$EnvFile     = Join-Path $ProjectRoot '.env'
$Stamp       = Get-Date -Format 'yyyy-MM-dd_HHmmss'
$LogFile     = Join-Path $Dest ("backup-log-{0}.txt" -f (Get-Date -Format 'yyyy-MM'))

function Write-Log($msg) {
    $line = "{0}  {1}" -f (Get-Date -Format 'o'), $msg
    Write-Host $line
    if (Test-Path $Dest) { $line | Out-File -FilePath $LogFile -Append -Encoding utf8 }
}

function Get-DotEnv($path) {
    $h = @{}
    foreach ($l in Get-Content $path) {
        $t = $l.Trim()
        if ($t -and -not $t.StartsWith('#') -and $t.Contains('=')) {
            $kv = $t.Split('=', 2)
            $h[$kv[0].Trim()] = $kv[1].Trim()
        }
    }
    return $h
}

# --- Preflight ---------------------------------------------------------------
if (-not (Test-Path $EnvFile)) { throw ".env not found at $EnvFile - run from the project or pass the right root." }
$envh = Get-DotEnv $EnvFile
$dbUser   = if ($envh.DB_USERNAME) { $envh.DB_USERNAME } else { 'postgres' }
$uploadRaw = if ($envh.UPLOAD_LOCATION) { $envh.UPLOAD_LOCATION } else { './library' }

# Resolve UPLOAD_LOCATION (may be relative like ./library, or absolute D:/...).
if ([System.IO.Path]::IsPathRooted($uploadRaw)) {
    $LibrarySrc = $uploadRaw
} else {
    $LibrarySrc = Join-Path $ProjectRoot ($uploadRaw -replace '^\./', '')
}

try { docker info --format '{{.ServerVersion}}' | Out-Null }
catch { throw "Docker does not appear to be running. Start Docker Desktop and retry." }

$pgUp = (docker ps --filter 'name=immich-postgres' --format '{{.Names}}')
if ($pgUp -ne 'immich-postgres') { throw "Container 'immich-postgres' is not running - start the Immich stack first." }

# Destination layout
$DbDir  = Join-Path $Dest 'db'
$LibDst = Join-Path $Dest 'library'
$CfgDir = Join-Path $Dest 'config'
New-Item -ItemType Directory -Force -Path $Dest, $DbDir, $LibDst, $CfgDir | Out-Null

Write-Log "===== BACKUP START -> $Dest ====="
Write-Log "library source: $LibrarySrc"

# --- 1. Postgres logical dump (consistent) -----------------------------------
# Dump INSIDE the container to a file, then docker-cp it out. This avoids the
# PowerShell pitfalls of redirecting native stdout (UTF-16 re-encoding, the CR
# that `docker exec -t` injects) that would corrupt a .sql stream.
$DumpName  = "immich-db-$Stamp.sql"
$DumpLocal = Join-Path $DbDir $DumpName
Write-Log "pg_dumpall -> $DumpName ..."
docker exec immich-postgres sh -c "pg_dumpall --clean --if-exists -U $dbUser > /tmp/pv-dump.sql"
if ($LASTEXITCODE -ne 0) { throw "pg_dumpall failed (exit $LASTEXITCODE)." }
docker cp immich-postgres:/tmp/pv-dump.sql "$DumpLocal"
if ($LASTEXITCODE -ne 0) { throw "docker cp of the dump failed (exit $LASTEXITCODE)." }
docker exec immich-postgres rm -f /tmp/pv-dump.sql | Out-Null
$dumpMB = [math]::Round((Get-Item $DumpLocal).Length / 1MB, 1)
Write-Log "DB dump OK ($dumpMB MB)."

# --- 2. Photo library mirror -------------------------------------------------
if (-not (Test-Path $LibrarySrc)) { throw "Library source not found: $LibrarySrc (check UPLOAD_LOCATION in .env)." }
Write-Log "robocopy library mirror ..."
# /MIR mirror, /R:2 retries, /W:5 wait, /NFL/NDL/NP quiet, /XJ skip junctions.
robocopy "$LibrarySrc" "$LibDst" /MIR /R:2 /W:5 /XJ /NFL /NDL /NP | Out-Null
$rc = $LASTEXITCODE
# robocopy: 0-7 = success (8+ = real failure). Reset so the script doesn't abort.
if ($rc -ge 8) { throw "robocopy reported failures (exit $rc) - check the backup drive." }
$global:LASTEXITCODE = 0
Write-Log "library mirror OK (robocopy code $rc)."

# --- 3. Config (.env) --------------------------------------------------------
Copy-Item $EnvFile (Join-Path $CfgDir ".env-$Stamp") -Force
Write-Log "copied .env (contains secrets - keep this drive physically secure)."

# --- 4. Prune old DB dumps ---------------------------------------------------
$cutoff = (Get-Date).AddDays(-$KeepDays)
$old = Get-ChildItem $DbDir -Filter 'immich-db-*.sql' | Where-Object { $_.LastWriteTime -lt $cutoff }
foreach ($f in $old) { Remove-Item $f.FullName -Force; Write-Log "pruned old dump $($f.Name)" }

Write-Log "===== BACKUP DONE ====="
Write-Host ""
Write-Host "Backup complete -> $Dest" -ForegroundColor Green
Write-Host "  DB dump : $DumpLocal ($dumpMB MB)"
Write-Host "  library : $LibDst (mirrored)"
Write-Host "  config  : $CfgDir\.env-$Stamp"
Write-Host ""
Write-Host "Remember 3-2-1: this is a 2nd copy on a 2nd drive. For full safety," -ForegroundColor Yellow
Write-Host "rotate an occasional 3rd copy OFF-SITE. Test a restore (ops\restore.ps1)."
