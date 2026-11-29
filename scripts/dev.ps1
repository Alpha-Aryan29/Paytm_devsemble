# PowerShell helper for Mitra Local (runs independently of Paytm_devsemble on :8001 / :5174)
param([Parameter(Position = 0)][string]$Target = "help")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$Py = Join-Path $Backend ".venv\Scripts\python.exe"
$env:PYTHONIOENCODING = "utf-8"

switch ($Target) {
    "install" {
        Push-Location $Backend
        if (-not (Test-Path $Py)) { python -m venv .venv }
        & $Py -m pip install --disable-pip-version-check -r requirements.txt
        if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
        Pop-Location
        Push-Location $Frontend; npm install; Pop-Location
    }
    "test" {
        Push-Location $Backend; & $Py -m pytest -q; Pop-Location
    }
    "start-backend" {
        Push-Location $Backend
        & $Py -m uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
        Pop-Location
    }
    "start-frontend" {
        Push-Location $Frontend; npm run dev; Pop-Location
    }
    default {
        Write-Host "Targets: install | test | start-backend | start-frontend"
    }
}
