param(
    [int]$Port = 8000,
    [switch]$WithN8n,
    [switch]$ResetDemo
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  ReLoop TN / ReMedina — Full Orchestration Launcher" -ForegroundColor Cyan
Write-Host "  Backend API + YOLO11s Vision + Dashboard + Agents" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

# Check YOLO vision model self-test
$modelPath = Join-Path $root "backend\vision_model\model.onnx"
if (Test-Path $modelPath) {
    Write-Host "[OK] YOLO11s ONNX model installed: $modelPath" -ForegroundColor Green
} else {
    Write-Host "[WARN] backend\vision_model\model.onnx missing!" -ForegroundColor Yellow
}

if ($WithN8n) {
    $n8nScript = Join-Path $root "start_n8n.ps1"
    if (Test-Path $n8nScript) {
        Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", $n8nScript
        Write-Host "[OK] Started n8n on http://localhost:5678" -ForegroundColor Green
    }
}

$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.AddressState -eq "Preferred" } |
    Sort-Object InterfaceAlias

foreach ($ip in $ips) {
    Write-Host ("  LAN  ({0}) -> http://{1}:{2}   Dashboard: http://{1}:{2}/dashboard/" -f $ip.InterfaceAlias, $ip.IPAddress, $Port) -ForegroundColor Gray
}
Write-Host ("  Local -> http://127.0.0.1:{0}/docs   Dashboard: http://127.0.0.1:{0}/dashboard/" -f $Port) -ForegroundColor White
Write-Host ("  Collector -> http://127.0.0.1:{0}/collector" -f $Port) -ForegroundColor White

Set-Location $root
if ($ResetDemo) {
    Start-Job -ScriptBlock {
        param($p)
        Start-Sleep -Seconds 3
        try { Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$p/api/v1/admin/demo/reset" | Out-Null } catch {}
    } -ArgumentList $Port | Out-Null
}

& $py -m uvicorn app.main:app --app-dir (Join-Path $root "backend") --host 0.0.0.0 --port $Port
