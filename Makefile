ENGINE := services/engine
VENV := $(ENGINE)/.venv
PY := $(VENV)/bin/python
SCENARIO ?= family-trip

.PHONY: help up down logs install dev migrate test lint format contracts bedrock-smoke bedrock-journey mcp-smoke deploy-smoke deploy-ec2 benchmark seed evaluate web-integration

help:
	@echo "up       Start db + engine with Docker Compose"
	@echo "down     Stop the stack"
	@echo "logs     Follow engine logs"
	@echo "install  Create local venv for the engine (no Docker)"
	@echo "dev      Run the engine locally with reload"
	@echo "migrate  Apply database migrations"
	@echo "test     Run engine tests"
	@echo "lint     Ruff lint + format check"
	@echo "format   Apply Ruff formatting"
	@echo "contracts Regenerate packages/contracts from engine models"
	@echo "bedrock-smoke Live Bedrock extraction, sanitized trace (BEDROCK_RUNS=3 runs 5 synthetic sentences each)"
	@echo "bedrock-journey Live Bedrock drafts through a running engine, then a change that must open a review"
	@echo "mcp-smoke Check a running MCP endpoint (MCP_URL=..., WRITE=1 runs the demo journey)"
	@echo "deploy-smoke Build the image and check a fresh Compose deployment, then remove it"
	@echo "deploy-ec2 Deploy the committed code to the EC2 host with HTTPS (EC2_IP=..., EC2_KEY=~/.ssh/continuum-ec2.pem)"
	@echo "benchmark Latency p50/p95 against a running demo engine (ENGINE_URL=..., RUNS=50)"
	@echo "seed     Reset demo data to a scenario (SCENARIO=family-trip|study-deadline|negative-unrelated-event|empty)"
	@echo "web-integration Browser tests of the web app against a running demo engine (DEMO_API_TOKEN, DEMO_RESET_KEY)"
	@echo "evaluate Run the 40 labeled cases against a running demo engine (EVAL_URL=...; EVAL_OTHER_URL=... adds the cross-account case)"

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f engine

install:
	python3.12 -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -e "$(ENGINE)[dev]"

dev:
	cd $(ENGINE) && .venv/bin/uvicorn app.main:app --reload --port 8000

migrate:
	@if docker compose ps --status running engine 2>/dev/null | grep -q engine; then \
		docker compose exec engine alembic upgrade head; \
	else \
		cd $(ENGINE) && .venv/bin/alembic upgrade head; \
	fi

test:
	cd $(ENGINE) && .venv/bin/pytest

lint:
	cd $(ENGINE) && .venv/bin/ruff check . && .venv/bin/ruff format --check .

format:
	cd $(ENGINE) && .venv/bin/ruff format . && .venv/bin/ruff check --fix .

contracts:
	$(PY) scripts/export_contracts.py

bedrock-smoke:
	$(PY) scripts/bedrock_smoke.py $(if $(BEDROCK_RUNS),--runs $(BEDROCK_RUNS))

bedrock-journey:
	$(PY) scripts/bedrock_journey.py

MCP_URL ?= http://localhost:8000/mcp
mcp-smoke:
	$(PY) scripts/mcp_smoke.py --url $(MCP_URL) $(if $(WRITE),--write)

deploy-ec2:
	scripts/deploy_ec2.sh $(EC2_IP) $(EC2_KEY)

deploy-smoke:
	PYTHON=$(PY) scripts/deploy_smoke.sh

ENGINE_URL ?= http://localhost:8000
RUNS ?= 50
benchmark:
	$(PY) scripts/benchmark.py --url $(ENGINE_URL) --runs $(RUNS)

EVAL_URL ?= http://localhost:8000/api/v1
evaluate:
	$(PY) scripts/run_evaluations.py --url $(EVAL_URL) $(if $(EVAL_OTHER_URL),--other-url $(EVAL_OTHER_URL))

seed:
	@if docker compose ps --status running engine 2>/dev/null | grep -q engine; then \
		docker compose exec engine python -m app.seed $(SCENARIO); \
	else \
		cd $(ENGINE) && .venv/bin/python -m app.seed $(SCENARIO); \
	fi

web-integration:
	cd apps/web && npm run test:integration
