param([switch]$Integration)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
uv run --frozen python scripts/generate_proto.py
if ($LASTEXITCODE -ne 0) { throw 'Falló protoc' }
uv run --frozen ruff check .
if ($LASTEXITCODE -ne 0) { throw 'Falló lint' }
uv run --frozen ruff format --check .
if ($LASTEXITCODE -ne 0) { throw 'Falló formato' }
if ($Integration) {
    if (-not $env:TEST_DATABASE_URL) { throw 'Define TEST_DATABASE_URL de una base de pruebas' }
    uv run --frozen pytest -q
} else { uv run --frozen pytest -q -m 'not integration' }
if ($LASTEXITCODE -ne 0) { throw 'Fallaron pruebas' }
Push-Location frontend
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw 'Falló frontend' }
} finally { Pop-Location }
