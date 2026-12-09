$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'Instala uv: https://docs.astral.sh/uv/getting-started/installation/'
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw 'Instala Node.js 24 LTS: https://nodejs.org/'
}
if (-not (Test-Path -LiteralPath '.env')) { Copy-Item -LiteralPath '.env.example' -Destination '.env' }
uv sync --frozen
if ($LASTEXITCODE -ne 0) { throw 'Falló uv sync' }
uv run --frozen python scripts/generate_proto.py
if ($LASTEXITCODE -ne 0) { throw 'Falló la generación gRPC' }
Push-Location frontend
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw 'Falló npm ci' }
} finally { Pop-Location }
Write-Host 'Entorno preparado. Configura .env, ejecuta migraciones y abre los servicios según README.md.'
