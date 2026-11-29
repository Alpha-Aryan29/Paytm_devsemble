# Windows equivalent of the Makefile targets.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 <install|test|reset-demo|start-backend|start-frontend|start>
param([Parameter(Position = 0)][string]$Target = "help")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"

function Install-All {
    Push-Location $Backend
    if (-not (Test-Path $Py)) { python -m venv .venv }
    & $Py -m pip install --disable-pip-version-check -r requirements.txt
    if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
    Pop-Location
    Push-Location $Frontend; npm install; Pop-Location
}

function Start-Backend {
    Push-Location $Backend
    & $Py -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
    Pop-Location
}

function Start-Frontend { Push-Location $Frontend; npm run dev; Pop-Location }

switch ($Target) {
    "install"        { Install-All }
    "test"           { Push-Location $Backend; & $Py -m pytest -q; Pop-Location }
    "reset-demo"     { & $Py (Join-Path $Root "scripts\reset_demo.py") --reset }
    "start-backend"  { Start-Backend }
    "start-frontend" { Start-Frontend }
    "start" {
        Start-Process powershell -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", $PSCommandPath, "start-backend"
        Start-Frontend
    }
    default { Write-Host "Targets: install | test | reset-demo | start-backend | start-frontend | start" }
}
