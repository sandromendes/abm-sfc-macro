PYTHON ?= python
PYTEST ?= pytest
OUTPUT_DIR ?= data/results/exp_default
T0_DIR ?= data/t0

.PHONY: help install test test-sfc simulate explore api lint

help:
	@echo "Targets disponíveis:"
	@echo "  make test       - Executa toda a suíte de testes"
	@echo "  make test-sfc   - Executa testes de invariantes contábeis SFC e reprodutibilidade"
	@echo "  make simulate   - Gera estado t0 e executa varredura de cenários + Monte Carlo"
	@echo "  make api        - Inicia o servidor FastAPI com DuckDB OLAP"
	@echo "  make lint       - Verifica estilo e tipagem (ruff / mypy)"

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTEST)

test-sfc:
	$(PYTEST) tests/property tests/integration -v

simulate:
	$(PYTHON) -m scenario_generator.cli --config configs/base/default_scenario.json --out-dir $(T0_DIR) --seed-t0 42
	$(PYTHON) -m economic_scenario.cli --t0-dir $(T0_DIR) --sweep configs/experiments/policy_sweep.json --out-dir $(OUTPUT_DIR) --master-seed 202601

api:
	$(PYTHON) -m uvicorn economic_explorer.api:app --reload --port 8000

lint:
	$(PYTHON) -m ruff check . || true
	$(PYTHON) -m mypy libs services sdks tests || true
