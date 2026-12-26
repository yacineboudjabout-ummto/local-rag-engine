# Run `make help` for a list of commands.
SHELL := /bin/bash
.DEFAULT_GOAL := help

PYTHON ?= python3
VENV := backend/.venv
PY := $(VENV)/bin/python
# PyTorch's default Linux wheels bundle several GB of CUDA libraries. Use the CPU build unless an
# NVIDIA driver is present. Override with: make install TORCH_INDEX=https://...
TORCH_INDEX ?= $(shell command -v nvidia-smi >/dev/null 2>&1 && echo https://pypi.org/simple || echo https://download.pytorch.org/whl/cpu)

.PHONY: help install install-backend install-frontend setup start dev backup restore media backend frontend build examples \
        test test-backend test-frontend e2e lint lint-backend lint-frontend format types benchmark evaluate clean reset-data

help: ## Show this list
	@grep -E '^[a-z0-9-]+:.*##' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

install: install-backend install-frontend setup ## Install everything and download the models

install-backend: $(VENV)/bin/pip
	$(VENV)/bin/pip install --quiet --upgrade pip
	$(VENV)/bin/pip install --index-url $(TORCH_INDEX) torch
	$(VENV)/bin/pip install -e "backend[dev]"

$(VENV)/bin/pip:
	@$(PYTHON) -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11 or newer is required"; exit 1; }
	@$(PYTHON) -m venv $(VENV) || { echo "Install the venv module first: sudo apt install python3-venv"; exit 1; }

install-frontend:
	cd frontend && npm ci --no-fund --no-audit

setup: ## Create the database and indexes, download the models
	@test -f .env || cp .env.example .env
	cd backend && .venv/bin/python scripts/setup.py

start: ## Start the application for daily use
	@scripts/run.sh start

dev: ## Start it for development, with reloading in the browser
	@scripts/run.sh dev

backup: ## Save the library to one file, e.g. make backup FILE=/media/usb/library.zip
	@$(PY) backend/scripts/backup.py create $(if $(FILE),"$(abspath $(FILE))")

restore: ## Bring a library back, e.g. make restore FILE=library.zip
	@test -n "$(FILE)" || { echo "Say which file: make restore FILE=library.zip"; exit 1; }
	@$(PY) backend/scripts/backup.py restore "$(abspath $(FILE))"

backend: ## Start only the API on port 8000
	@cd backend && exec .venv/bin/python -m app.main

frontend: ## Start only the web interface on port 3000
	@cd frontend && exec npm run --silent dev

build: ## Build the web interface for production
	cd frontend && npm run build

examples: ## Add the example documents to a running backend
	@$(PY) scripts/load_examples.py

test: ## Run all tests
	@$(MAKE) --no-print-directory test-backend
	@$(MAKE) --no-print-directory test-frontend

test-backend:
	@scripts/test_backend.sh

test-frontend:
	@cd frontend && npm test --silent

e2e: ## Test the main flow in a browser, on a temporary library
	@cd frontend && npm run --silent e2e

media: ## Record the pictures of the README again
	cd frontend && npx playwright test --config playwright.media.config.ts
	@$(PY) scripts/make_gifs.py

lint: lint-backend lint-frontend ## Check style and types of both parts

lint-backend:
	$(VENV)/bin/ruff check backend scripts
	$(VENV)/bin/ruff format --check backend scripts
	cd backend && .venv/bin/mypy app

lint-frontend:
	cd frontend && npm run --silent lint && npm run --silent typecheck

format: ## Format the Python code
	$(VENV)/bin/ruff check --fix backend scripts
	$(VENV)/bin/ruff format backend scripts

types: ## Regenerate the frontend's API types from the backend
	cd backend && .venv/bin/python scripts/export_openapi.py ../frontend/types/openapi.json
	cd frontend && npm run --silent types

benchmark: ## Compare all strategies, e.g. make benchmark ARGS="--repeats 5"
	@cd backend && .venv/bin/python scripts/run_benchmark.py $(ARGS)

evaluate: ## Evaluate one strategy, e.g. make evaluate ARGS="--strategy dense"
	@cd backend && .venv/bin/python scripts/run_evaluation.py $(ARGS)

clean: ## Remove caches and build output, never your documents
	rm -rf frontend/.next frontend/.next-e2e frontend/test-results frontend/playwright-report frontend/*.tsbuildinfo backend/*.egg-info backend/build
	rm -rf backend/.pytest_cache backend/.ruff_cache backend/.mypy_cache .ruff_cache backend/.coverage
	find backend scripts -name __pycache__ -type d -not -path '*/.venv/*' -prune -exec rm -rf {} +

reset-data: ## Delete the library, indexes and run history (asks first)
	@read -r -p "Delete all uploaded documents, indexes, settings and results in data/? Type yes: " answer; \
	 [[ $$answer == yes ]] || { echo "Nothing was deleted."; exit 1; }; \
	 find data -type f -not -name .gitkeep -delete; find data -mindepth 2 -type d -empty -delete; echo "Deleted."
