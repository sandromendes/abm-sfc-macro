from __future__ import annotations

import os
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query

from economic_explorer.olap import DuckDBExplorer

DEFAULT_RESULTS = Path(os.getenv("ABM_SFC_RESULTS_DIR", "data/results/exp_policy_sweep_01"))
app = FastAPI(title="ABM+SFC Economic Explorer API", version="0.1.0")


def _get_explorer(results_dir: str | None = None) -> DuckDBExplorer:
    target = Path(results_dir) if results_dir else DEFAULT_RESULTS
    if not (target / "metrics.parquet").exists():
        raise HTTPException(status_code=404, detail=f"metrics.parquet não encontrado em {target}")
    return DuckDBExplorer(target)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/v1/monte-carlo")
def monte_carlo(
    metric: str = Query(default="gdp"),
    scenario_id: str | None = Query(default=None),
    results_dir: str | None = Query(default=None),
) -> dict:
    explorer = _get_explorer(results_dir)
    try:
        data = explorer.query_monte_carlo_bands(metric=metric, scenario_id=scenario_id)
        return {"metric": metric, "bands": data}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/v1/impact-analysis")
def impact_analysis(results_dir: str | None = Query(default=None)) -> dict:
    explorer = _get_explorer(results_dir)
    return {"impacts": explorer.query_impact_decomposition()}


@app.get("/api/v1/sfc-audit")
def sfc_audit(results_dir: str | None = Query(default=None)) -> dict:
    explorer = _get_explorer(results_dir)
    return explorer.query_sfc_audit()
