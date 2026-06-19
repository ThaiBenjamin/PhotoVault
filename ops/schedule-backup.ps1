# =============================================================================
# PhotoVault - register a nightly backup as a Windows Scheduled Task.
# Run as Administrator (once). Idempotent: re-running updates the task.
#
# USAGE:
#   powershell -ExecutionPolicy Bypass -File ops\schedule-backup.ps1 -Dest E:\PhotoVaultBackup
#   # different time (default 02:30) or retention:
#   powershell -ExecutionPolicy Bypass -File ops\schedule-backup.ps1 -Dest E:\PhotoVaultBackup -At 03:15 -KeepDays 60
#
# Removes the task:
#   Unregister-ScheduledTask -TaskName 'PhotoVault Nightly Backup' -Confirm:$false
# =============================================================================
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Dest,
    [string]$At = '02:30',
    [int]$KeepDays = 30
)

$ErrorActionPreference = 'Stop'
$TaskName = 'PhotoVault Nightly Backup'
$Script   = Join-Path $PSScriptRoot 'backup.ps1'
if (-not (Test-Path $Script)) { throw "backup.ps1 not found next to this script." }

$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument ("-NoProfile -ExecutionPolicy Bypass -File `"{0}`" -Dest `"{1}`" -KeepDays {2}" -f $Script, $Dest, $KeepDays)

$trigger = New-ScheduledTaskTrigger -Daily -At $At

# Run whether or not the user is logged on; wake the machine; don't run on battery only.
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Settings $settings -RunLevel Highest -Force | Out-Null

Write-Host "Scheduled '$TaskName' daily at $At -> $Dest (keep $KeepDays days)." -ForegroundColor Green
Write-Host "Verify:   Get-ScheduledTask -TaskName '$TaskName'"
Write-Host "Run now:  Start-ScheduledTask -TaskName '$TaskName'"
