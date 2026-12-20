.DEFAULT_GOAL := help
SHELL := /bin/bash

.PHONY: help install dev lint test test-front build docker run smoke release-check scaffold api-types doctor clean

help: ## Show these targets
	@grep -hE '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

install: ## Install backend + frontend dependencies from lockfiles
	uv sync --frozen --extra dev --extra postgres
	pnpm --dir frontend install --frozen-lockfile

dev: ## API (reload) + Vite dev server
	./scripts/dev.sh

lint: ## Ruff over backend sources and tests
	uv run ruff check src/ tests/

test: ## Backend test suite
	uv run pytest -q tests/

test-front: ## Frontend typecheck, unit tests and production build
	pnpm --dir frontend typecheck
	pnpm --dir frontend test
	pnpm --dir frontend build

build: ## Build the runtime container image
	docker compose build app

run: ## Run the stack and follow app logs
	docker compose up -d --build
	docker compose logs -f app

smoke: ## Everything CI checks, locally
	./scripts/smoke.sh

release-check: ## Verify the working tree is ready for a tag
	uv run ruff check src/ tests/
	uv run pytest -q tests/
	@test -f CHANGELOG.md || (echo "CHANGELOG.md is missing" && exit 1)
	@grep -q "^## \[Unreleased\]" CHANGELOG.md || (echo "CHANGELOG.md has no [Unreleased] section" && exit 1)

scaffold: ## Scaffold a full-stack module: make scaffold NAME=tickets
	@test -n "$(NAME)" || (echo "Usage: make scaffold NAME=<snake_case_name>" && exit 1)
	uv run python scripts/scaffold_module.py $(NAME)

api-types: ## Export FastAPI OpenAPI schemas to frontend/src/api/openapi.generated.ts
	uv run python scripts/sync_api_types.py

doctor: ## Check environment, storage, features and readiness
	uv run python -m deltaseed.doctor

clean: ## Remove local build and test caches
	rm -rf .pytest_cache .ruff_cache dist build
	find . -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
