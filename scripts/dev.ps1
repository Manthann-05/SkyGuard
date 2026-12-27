param(
  [ValidateSet("check", "lint", "typecheck", "test", "gradients", "contracts", "eval", "up", "down")]
  [string]$Task = "check"
)

$ErrorActionPreference = "Stop"

# Ensure Docker Desktop binary path is available in fresh shells
$dockerBin = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin"
if ((Test-Path $dockerBin) -and ($env:Path -notlike "*$dockerBin*")) {
  $env:Path = "$dockerBin;$env:Path"
}

switch ($Task) {
  "gradients" {
    node scripts/check_no_gradients.mjs
  }
  "lint" {
    uv run ruff check apps/api apps/worker ml scripts
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    pnpm lint:web
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    pnpm format:check
  }
  "typecheck" {
    uv run mypy apps/api/src apps/worker/src ml/src
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    pnpm typecheck:web
  }
  "test" {
    uv run pytest
  }
  "eval" {
    uv run --package skyguard-ml python -m skyguard_ml.eval.runner
  }
  "contracts" {
    uv run python scripts/export_openapi.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    pnpm contracts:types
  }
  "up" {
    docker compose -f infra/docker-compose.yml up --build -d
  }
  "down" {
    docker compose -f infra/docker-compose.yml down
  }
  "check" {
    & $PSCommandPath gradients
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $PSCommandPath lint
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $PSCommandPath typecheck
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $PSCommandPath test
  }
}
