# Start the ReMedina backend for the demo: uvicorn on 0.0.0.0 (reachable from a phone on the same Wi-Fi).
#
#   powershell -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1            # port 8000
#   powershell -ExecutionPolicy Bypass -File .\scripts\start_backend.ps1 -Port 8001 -Reload
#
# Prints the laptop LAN IP(s): put http://<ip>:<port> in the game settings screen, open
# http://<ip>:<port>/dashboard/ on the phone. If the phone cannot connect, allow the port ONCE (PowerShell as admin):
#   New-NetFirewallRule -DisplayName "ReMedina backend 8000" -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
# (and set the Wi-Fi network to "Private" in Windows settings). .env is read by the backend itself (never printed).
param([int]$Port = 8000, [switch]$Reload)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.AddressState -eq "Preferred" } |
    Sort-Object InterfaceAlias
Write-Host ""
Write-Host "ReMedina backend on 0.0.0.0:$Port  (repo $root)"
foreach ($ip in $ips) {
    Write-Host ("  {0,-28} dashboard http://{1}:{2}/dashboard/   game server http://{1}:{2}" -f $ip.InterfaceAlias, $ip.IPAddress, $Port)
}
Write-Host "  this laptop: http://localhost:$Port/dashboard/   API docs http://localhost:$Port/docs"
Write-Host ""

$env:REMEDINA_PORT = "$Port"
$uvArgs = @("-m", "uvicorn", "app.main:app", "--app-dir", (Join-Path $root "backend"), "--host", "0.0.0.0", "--port", "$Port")
if ($Reload) { $uvArgs += "--reload" }
Set-Location $root
& $py @uvArgs
