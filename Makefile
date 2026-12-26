.PHONY: up down check lint typecheck test check-gradients contracts eval

up:
	docker compose -f infra/docker-compose.yml up --build -d

down:
	docker compose -f infra/docker-compose.yml down

check-gradients:
	node scripts/check_no_gradients.mjs

lint:
	uv run ruff check apps/api apps/worker scripts
	pnpm lint:web
	pnpm format:check

typecheck:
	uv run mypy apps/api/src apps/worker/src
	pnpm typecheck:web

test:
	uv run pytest

contracts:
	uv run python scripts/export_openapi.py
	pnpm contracts:types

check: check-gradients lint typecheck test

eval:
	@echo "Evaluation harness will be implemented in Phase 2 (ml/eval/)."
	@exit 1
