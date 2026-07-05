# Makefile — the single entry point for every common dev task.
#
# Why Make and not a Taskfile: this repo is a Python-and-Docker-first
# monorepo; `make` is preinstalled everywhere the project will run (Linux CI
# runners, any dev laptop) with zero extra install, and the task list here
# is simple enough that Taskfile's extra YAML-based features (typed vars,
# includes across modules) wouldn't earn their keep. If the task graph gets
# meaningfully more complex later (e.g. real cross-service build pipelines),
# revisit — Taskfile is the documented upgrade path, not a rejected idea.

.PHONY: help install lint format typecheck test test-cov up down logs ps \
        clean seed pre-commit-install

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

install: ## Install all Python workspace packages + frontend deps
	uv sync --all-packages
	cd frontend && npm install

pre-commit-install: ## Install git pre-commit hooks
	uv run pre-commit install

lint: ## Run ruff lint across the whole monorepo
	uv run ruff check .

format: ## Auto-format all Python code with ruff
	uv run ruff format .

typecheck: ## Run mypy in strict mode against the backend
	uv run mypy --config-file=mypy.ini backend/src

test: ## Run backend unit + integration tests
	uv run pytest backend/tests -v

test-cov: ## Run tests with coverage report
	uv run pytest backend/tests --cov=opspilot --cov-report=term-missing

up: ## Start the full local stack (all services, DB, observability)
	docker compose up --build

down: ## Stop and remove all containers + networks
	docker compose down

ps: ## Show status of all running containers
	docker compose ps

logs: ## Tail logs from every service
	docker compose logs -f

clean: ## Remove caches, build artifacts, and local volumes
	rm -rf .mypy_cache .ruff_cache .pytest_cache htmlcov .coverage
	find . -type d -name "__pycache__" -exec rm -rf {} +
	docker compose down -v

seed: ## Seed the local database with baseline demo data
	uv run python scripts/seed_dev_data.py
