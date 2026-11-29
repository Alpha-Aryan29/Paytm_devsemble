# Windows equivalent of the Makefile targets.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 <target>
#   install        venv + pip install + npm install
#   test           backend tests
#   reset-demo     reset the database to the demo state
#   start          dev servers (backend :8000 with reload, Vite :5173)
#   demo           LIVE DEMO: reset data, build, serve on the Wi-Fi address (backend :8000, app :4173)
#   lan-url        print the URLs a phone on the same Wi-Fi should open
param([Parameter(Position = 0)][string]$Target = "help")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"

function Get-LanIp {
    # Prefer the Wi-Fi adapter's private IPv4; skip virtual adapters. Falls back to localhost.
    $candidates = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -match '^(192\.168\.|10\.|172\.(1[6-9]|2\d|3[01])\.)' -and
                       $_.InterfaceAlias -notmatch 'vEthernet|WSL|VirtualBox|VMware|Hyper-V|Loopback' } |
        Sort-Object { if ($_.InterfaceAlias -match 'Wi-?Fi|WLAN|Wireless') { 0 } else { 1 } }
    $first = $candidates | Select-Object -First 1
    if ($first) { return $first.IPAddress }
    return "localhost"
}

function Install-All {
    Push-Location $Backend
    if (-not (Test-Path $Py)) { python -m venv .venv }
    & $Py -m pip install --disable-pip-version-check -r requirements.txt
    if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
    Pop-Location
    Push-Location $Frontend; npm install; Pop-Location
}

function Start-Backend([switch]$Reload) {
    Push-Location $Backend
    $reloadArg = @()
    if ($Reload) { $reloadArg = @("--reload") }
    & $Py -m uvicorn app.main:app --host 0.0.0.0 --port 8000 @reloadArg
    Pop-Location
}

function Show-Urls([string]$ip, [int]$port) {
    Write-Host ""
    Write-Host "  Merchant dashboard (this laptop): http://localhost:$port" -ForegroundColor Cyan
    Write-Host "  Storefront for phones (same Wi-Fi): http://${ip}:$port/c/college-fest-tshirts" -ForegroundColor Green
    Write-Host "  API:                              http://${ip}:8000/health"
    Write-Host "  Login: sharma@printstudio.com / sharma123"
    if ($ip -eq "localhost") { Write-Host "  (No Wi-Fi address found: phones cannot connect.)" -ForegroundColor Yellow }
    Write-Host ""
}

switch ($Target) {
    "install"        { Install-All }
    "test"           { Push-Location $Backend; & $Py -m pytest -q; Pop-Location }
    "reset-demo"     { & $Py (Join-Path $Root "scripts\reset_demo.py") }
    "start-backend"  { Start-Backend -Reload }
    "serve-backend"  { Start-Backend }
    "start-frontend" { Push-Location $Frontend; npm run dev; Pop-Location }
    "start" {
        $ip = Get-LanIp
        $env:VITE_PUBLIC_BASE_URL = "http://${ip}:5173"
        Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", $PSCommandPath, "start-backend"
        Show-Urls $ip 5173
        Push-Location $Frontend; npm run dev; Pop-Location
    }
    "demo" {
        $ip = Get-LanIp
        & $Py (Join-Path $Root "scripts\reset_demo.py")
        $env:VITE_PUBLIC_BASE_URL = "http://${ip}:4173"   # baked into share links, QR and poster
        Push-Location $Frontend; npm run build; Pop-Location
        Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", $PSCommandPath, "serve-backend"
        Show-Urls $ip 4173
        Push-Location $Frontend; npm run preview; Pop-Location
    }
    "lan-url"        { Show-Urls (Get-LanIp) 4173 }
    default {
        Write-Host "Targets: install | test | reset-demo | start | demo | lan-url | start-backend | start-frontend"
    }
}
