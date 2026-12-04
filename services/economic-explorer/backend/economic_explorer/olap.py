from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List
import duckdb


class DuckDBExplorer:
    """
    Out-of-core OLAP query engine over Parquet files using DuckDB SQL.
    Avoids loading full Monte Carlo trajectories into application RAM.
    """

    def __init__(self, results_dir: Path) -> None:
        self.results_dir = Path(results_dir)
        self.metrics_file = self.results_dir / "metrics.parquet"
        self.snapshots_file = self.results_dir / "snapshots.parquet"

    def query_monte_carlo_bands(self, metric: str = "gdp", scenario_id: str | None = None) -> List[Dict[str, Any]]:
        allowed_metrics = {
            "gdp", "consumption", "government_spending", "price_index",
            "inflation_mom", "unemployment_rate", "informality_rate",
            "wage_bill", "fiscal_balance", "impact_direct", "impact_indirect", "impact_induced"
        }
        if metric not in allowed_metrics:
            raise ValueError(f"Métrica não permitida ou inexistente: {metric}")
        where_clause = "WHERE scenario_id = ?" if scenario_id else ""
        params = [scenario_id] if scenario_id else []
        sql = f"""
        SELECT
            scenario_id,
            month,
            quantile_cont({metric}, 0.10) AS p10,
            quantile_cont({metric}, 0.50) AS p50,
            quantile_cont({metric}, 0.90) AS p90,
            AVG({metric}) AS mean_val
        FROM read_parquet(?)
        {where_clause}
        GROUP BY scenario_id, month
        ORDER BY scenario_id, month
        """
        with duckdb.connect(":memory:") as con:
            cur = con.execute(sql, [str(self.metrics_file), *params])
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def query_impact_decomposition(self) -> List[Dict[str, Any]]:
        sql = """
        SELECT
            scenario_id,
            AVG(impact_direct) AS avg_direct,
            AVG(impact_indirect) AS avg_indirect,
            AVG(impact_induced) AS avg_induced,
            AVG(impact_direct + impact_indirect + impact_induced) AS avg_total_decomposed
        FROM read_parquet(?)
        GROUP BY scenario_id
        ORDER BY scenario_id
        """
        with duckdb.connect(":memory:") as con:
            cur = con.execute(sql, [str(self.metrics_file)])
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def query_sfc_audit(self) -> Dict[str, Any]:
        sql = """
        SELECT
            COUNT(*) AS total_rows,
            MAX(sfc_imbalance) AS max_imbalance,
            SUM(CASE WHEN NOT sfc_is_balanced THEN 1 ELSE 0 END) AS unbalanced_steps
        FROM read_parquet(?)
        """
        with duckdb.connect(":memory:") as con:
            cur = con.execute(sql, [str(self.metrics_file)])
            row = cur.fetchone()
            return {
                "total_rows": int(row[0] or 0),
                "max_imbalance": float(row[1] or 0.0),
                "unbalanced_steps": int(row[2] or 0),
                "is_fully_balanced": int(row[2] or 0) == 0,
            }
