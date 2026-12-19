# The same interface in every Resana repository (handbook §5). `make help` lists the targets.
.DEFAULT_GOAL := help
.PHONY: help install dev dev-bot down seed-demo token lint format test test-unit test-integration e2e \
        openapi api-types events chart images diagrams media media-capture docs config-table clean

MIRROR ?= docker.io
export MIRROR

help: ## list the targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: ## install Python and JavaScript dependencies from the lockfiles
	uv sync --locked --all-packages
	pnpm install --frozen-lockfile

dev: ## run the whole product locally with a stand-in for Core (panel :3900, portal :3910, API :8900)
	docker compose up --build --watch


down: ## stop the stack and drop its volumes
	docker compose down --volumes --remove-orphans

seed-demo: ## the e2e profile starts with the sandbox providers and the standard packages; nothing to load
	@echo 'nothing to seed: bootstrap runs at API start'

token: ## print an access token of a Core (v2) person: make token CLIENT=tik-web EMAIL=negar@diginow.example PASSWORD=...
	@uv run python scripts/core_session.py token $(or $(CLIENT),tik-web) $(EMAIL) $(PASSWORD)

lint: ## lint and type-check everything
	uv run ruff check . && uv run ruff format --check . && uv run mypy apps packages scripts
	pnpm format:check && pnpm -r lint && pnpm -r typecheck

format: ## format Python and TypeScript
	uv run ruff check --fix . && uv run ruff format .
	pnpm format

test: ## unit + integration + contract tests (needs Docker for Testcontainers)
	uv run pytest --cov
	pnpm -r test

test-unit: ## fast tests only, no Docker
	uv run pytest -m "not integration and not contract"
	pnpm -r test

test-integration: ## API tests against a real PostgreSQL 18
	uv run pytest -m integration

e2e: ## the Playwright journeys and axe checks against the e2e profile (needs TIK_DATABASE_URL)
	scripts/e2e-up.sh
	pnpm --filter web e2e --project=desktop-fa --project=mobile-fa --project=desktop-en; status=$$?; scripts/e2e-down.sh; exit $$status

openapi: ## export the OpenAPI document and regenerate the typed web client
	uv run python -m tik_api.export_openapi > apps/api/openapi.json
	cp apps/api/openapi.json contracts/openapi/tik.openapi.json
	$(MAKE) api-types

api-types:
	pnpm --filter web api:types

events: ## export the JSON Schema of every published event into contracts/events/
	uv run python -m tik_api.events.catalog contracts/events

chart: ## lint and validate the Helm chart
	helm dependency build deploy/helm/tik
	helm lint deploy/helm/tik --strict
	helm template tik deploy/helm/tik | kubeconform -strict -summary -kubernetes-version 1.37.0 \
	  -schema-location default \
	  -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json'

images: ## build every image for the local platform
	docker buildx bake --set '*.platform=' --load

diagrams: ## check the inline Mermaid architecture diagrams in the README
	@grep -q '^```mermaid' README.md

media: ## build the public apps and capture anonymous English screens in docs/media/public-en
	pnpm --filter web build
	pnpm --filter portal build
	$(MAKE) media-capture

media-capture: ## capture the current production builds in a fresh browser
	pnpm --filter web exec playwright test e2e/public-demo.spec.ts --project=demo --workers=1

config-table: ## regenerate docs/configuration.md from the code that reads the configuration
	uv run python scripts/config_table.py --write

docs: diagrams media config-table ## all generated documentation

clean: ## remove build output and caches
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis .coverage coverage.xml \
	  apps/*/.next apps/*/coverage apps/*/playwright-report apps/*/test-results deploy/helm/*/charts
