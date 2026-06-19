# Elevated helper: make the home Wi-Fi Private and open the PhotoVault ports to
# the LAN (Private profile only). Run as Administrator. Idempotent.
$ErrorActionPreference = 'Stop'
$log = 'C:\Users\bthai\Projects\LocalNas\.fw-setup.log'
"START $(Get-Date -Format o)" | Out-File $log -Encoding utf8

try {
    # Mark the current home Wi-Fi as Private (trusted) so Private-profile rules apply.
    foreach ($p in Get-NetConnectionProfile) {
        if ($p.NetworkCategory -eq 'Public') {
            Set-NetConnectionProfile -Name $p.Name -NetworkCategory Private
            "set '$($p.Name)' -> Private" | Out-File $log -Append -Encoding utf8
        }
    }

    $rules = @{ 'PhotoVault Immich 2283' = 2283; 'PhotoVault UI 8080' = 8080 }
    foreach ($name in $rules.Keys) {
        if (-not (Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue)) {
            New-NetFirewallRule -DisplayName $name -Direction Inbound -Action Allow `
                -Protocol TCP -LocalPort $rules[$name] -Profile Private | Out-Null
            "created rule '$name' (port $($rules[$name]))" | Out-File $log -Append -Encoding utf8
        } else {
            "rule '$name' already exists" | Out-File $log -Append -Encoding utf8
        }
    }
    "OK $(Get-Date -Format o)" | Out-File $log -Append -Encoding utf8
} catch {
    "ERR $($_.Exception.Message)" | Out-File $log -Append -Encoding utf8
}
