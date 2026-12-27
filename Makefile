.PHONY: up down check lint typecheck test check-gradients contracts eval

up:
	docker compose -f infra/docker-compose.yml up --build -d

down:
	docker compose -f infra/docker-compose.yml down

check-gradients:
	node scripts/check_no_gradients.mjs

lint:
	uv run ruff check apps/api apps/worker ml scripts
	pnpm lint:web
	pnpm format:check

typecheck:
	uv run mypy apps/api/src apps/worker/src ml/src
	pnpm typecheck:web

test:
	uv run pytest

contracts:
	uv run python scripts/export_openapi.py
	pnpm contracts:types

check: check-gradients lint typecheck test

eval:
	uv run --package skyguard-ml python -m skyguard_ml.eval.runner
