# =============================================================================
# PhotoVault - restore script (Windows / Docker Desktop)
# -----------------------------------------------------------------------------
# Restores from a backup made by ops\backup.ps1. TWO independent parts:
#   -DbDump <file>   restore the Postgres database from a .sql dump.
#   -LibrarySrc <dir> restore the photo library (robocopy) into UPLOAD_LOCATION.
# Run either or both. Both are DESTRUCTIVE to current data, so they require -Confirm.
#
# A backup you have never restored is a hope, not a backup. Test this at least
# once into the live stack (or a throwaway copy) and record the date in backup.md.
#
# USAGE:
#   # restore just the database:
#   powershell -ExecutionPolicy Bypass -File ops\restore.ps1 -DbDump E:\PhotoVaultBackup\db\immich-db-2026-06-19_020000.sql -Confirm
#   # restore just the photos:
#   powershell -ExecutionPolicy Bypass -File ops\restore.ps1 -LibrarySrc E:\PhotoVaultBackup\library -Confirm
#   # both at once:
#   powershell -ExecutionPolicy Bypass -File ops\restore.ps1 -DbDump <..> -LibrarySrc <..> -Confirm
# =============================================================================
[CmdletBinding()]
param(
    [string]$DbDump,
    [string]$LibrarySrc,
    [switch]$Confirm
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$EnvFile     = Join-Path $ProjectRoot '.env'
$ImmichCompose = Join-Path $ProjectRoot 'docker-compose.immich.yml'

function Get-DotEnv($path) {
    $h = @{}
    foreach ($l in Get-Content $path) {
        $t = $l.Trim()
        if ($t -and -not $t.StartsWith('#') -and $t.Contains('=')) {
            $kv = $t.Split('=', 2); $h[$kv[0].Trim()] = $kv[1].Trim()
        }
    }
    return $h
}

if (-not $DbDump -and -not $LibrarySrc) {
    throw "Nothing to do. Pass -DbDump <file> and/or -LibrarySrc <dir>. See the header for examples."
}
if (-not $Confirm) {
    throw "This OVERWRITES current data. Re-run with -Confirm once you're sure."
}
if (-not (Test-Path $EnvFile)) { throw ".env not found at $EnvFile." }
$envh = Get-DotEnv $EnvFile
$dbUser = if ($envh.DB_USERNAME) { $envh.DB_USERNAME } else { 'postgres' }

try { docker info --format '{{.ServerVersion}}' | Out-Null }
catch { throw "Docker is not running. Start Docker Desktop and retry." }

# --- Restore the database ----------------------------------------------------
if ($DbDump) {
    if (-not (Test-Path $DbDump)) { throw "DB dump not found: $DbDump" }
    Write-Host "Restoring Postgres from $DbDump ..." -ForegroundColor Cyan

    # Immich server must be down while the DB is replaced; Postgres stays up.
    docker compose -f $ImmichCompose stop immich-server | Out-Null

    $pgUp = (docker ps --filter 'name=immich-postgres' --format '{{.Names}}')
    if ($pgUp -ne 'immich-postgres') { docker compose -f $ImmichCompose up -d database | Out-Null; Start-Sleep -Seconds 8 }

    # Copy the dump into the container and apply it (avoids stdin encoding issues).
    docker cp "$DbDump" immich-postgres:/tmp/pv-restore.sql
    if ($LASTEXITCODE -ne 0) { throw "docker cp of the dump failed." }
    docker exec immich-postgres sh -c "psql -U $dbUser -d postgres -f /tmp/pv-restore.sql"
    if ($LASTEXITCODE -ne 0) { throw "psql restore failed (exit $LASTEXITCODE)." }
    docker exec immich-postgres rm -f /tmp/pv-restore.sql | Out-Null

    docker compose -f $ImmichCompose start immich-server | Out-Null
    Write-Host "Database restored. immich-server restarted." -ForegroundColor Green
}

# --- Restore the photo library ----------------------------------------------
if ($LibrarySrc) {
    if (-not (Test-Path $LibrarySrc)) { throw "Library backup not found: $LibrarySrc" }
    $uploadRaw = if ($envh.UPLOAD_LOCATION) { $envh.UPLOAD_LOCATION } else { './library' }
    if ([System.IO.Path]::IsPathRooted($uploadRaw)) { $LibraryDst = $uploadRaw }
    else { $LibraryDst = Join-Path $ProjectRoot ($uploadRaw -replace '^\./', '') }

    Write-Host "Restoring photo library: $LibrarySrc -> $LibraryDst" -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path $LibraryDst | Out-Null
    robocopy "$LibrarySrc" "$LibraryDst" /MIR /R:2 /W:5 /XJ /NFL /NDL /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy reported failures (exit $LASTEXITCODE)." }
    $global:LASTEXITCODE = 0
    Write-Host "Library restored." -ForegroundColor Green
}

Write-Host ""
Write-Host "Restore finished. Open http://localhost:2283 and verify people/albums/photos." -ForegroundColor Green
Write-Host "If the web UI shows 'Invalid user token', log out and back in (stale session)."
