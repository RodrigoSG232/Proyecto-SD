$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
uv sync --frozen
if ($LASTEXITCODE -ne 0) { throw 'Falló uv sync' }
uv run --frozen python scripts/generate_proto.py
if ($LASTEXITCODE -ne 0) { throw 'Falló protoc' }
Push-Location frontend
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw 'Falló npm ci' }
} finally { Pop-Location }
Write-Host 'Entorno listo. Configura DATABASE_URL y sigue README.md; tu .env existente se conserva.'
