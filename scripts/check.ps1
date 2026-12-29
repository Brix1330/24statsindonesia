$ErrorActionPreference = "Stop"

Write-Host "==> Ruff Lint" -ForegroundColor Cyan
uv run ruff check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Ruff Format" -ForegroundColor Cyan
uv run ruff format --check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> ty Type Check" -ForegroundColor Cyan
uv run ty check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Biome Check" -ForegroundColor Cyan
biome check .
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> Pytest" -ForegroundColor Cyan
uv run pytest
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "==> JS Tests" -ForegroundColor Cyan
node --test tests/js/*.test.js
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "All checks passed!" -ForegroundColor Green
