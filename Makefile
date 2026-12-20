# Common tasks. Run `make help` to list them.
# Needs uv (https://docs.astral.sh/uv/) for `make install` and `make lock`.

PYTHON ?= .venv/bin/python
UV ?= uv

.PHONY: help install lock run web test lint check docker

help: ## List the available commands
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  make %-8s %s\n", $$1, $$2}'

install: ## Create .venv (Python 3.11) and install everything for development
	test -d .venv || $(UV) venv --python 3.11 .venv
	$(UV) pip install --python $(PYTHON) -r requirements-dev.txt

lock: ## Re-pin dependencies after editing requirements.in or requirements-dev.in
	$(UV) pip compile requirements-dev.in --universal --python-version 3.11 --no-header -o requirements-dev.txt
	$(UV) pip compile requirements.in --universal --python-version 3.11 --no-header -c requirements-dev.txt -o requirements.txt

run: ## Start the API on http://127.0.0.1:8000
	$(PYTHON) -m uvicorn src.api.main:app --reload --host 127.0.0.1 --port 8000

web: ## Start the dashboard on http://localhost:5173 (needs Node.js 20+)
	test -d frontend/node_modules || (cd frontend && npm ci)
	cd frontend && npm run dev

test: ## Run the tests
	$(PYTHON) -m pytest -q

lint: ## Check for syntax errors and undefined names
	$(PYTHON) -m ruff check .

check: ## Run the same checks as CI: lint, compile, import the API, tests
	@status=0; \
	$(PYTHON) -m ruff check . || status=1; \
	$(PYTHON) -m compileall -q src scripts tests || status=1; \
	$(PYTHON) -c "import src.api.main" || status=1; \
	$(PYTHON) -m pytest -q || status=1; \
	exit $$status

docker: ## Build and start the API and dashboard with Docker Compose
	docker compose up --build
