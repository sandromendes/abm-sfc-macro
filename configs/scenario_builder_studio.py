import copy
import getpass
import hashlib
import json
import os
from pathlib import Path
import platform
import sqlite3
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import uuid
from datetime import datetime, timezone
import customtkinter as ctk


APP_VERSION = "2.1.0"

DEFAULT_SCENARIO: dict = {
    "schema_version": "2.0.0",
    "app_version": APP_VERSION,
    "json_version": 1,
    "experiment_id": "exp_baseline_macro_sfc_001",
    "t0_id": "t0_seed42_nh500_nf60",
    "experiment_name": "baseline_macro_sfc",
    "is_baseline": True,
    "baseline_scenario_id": "scn_baseline",
    "seed_t0": 42,
    "master_seed": 20261201,
    "replicates_per_scenario": 30,
    "months": 24,
    "snapshot_interval_months": 3,
    "sfc_tolerance": 1e-8,
    "population": {
        "n_households": 500,
        "n_firms": 60,
        "income_lognormal_mu": 7.8,
        "income_lognormal_sigma": 0.55,
        "pareto_alpha": 2.4,
        "pareto_quantile_threshold": 0.85,
        "mpc_base": 0.72,
        "mpc_min": 0.25,
        "mpc_max": 0.95,
        "initial_household_cash_months_income": 1.5,
        "initial_household_debt_ratio": 0.10,
    },
    "labor_market": {
        "base_unemployment_rate": 0.08,
        "base_informality_rate": 0.36,
        "minimum_wage": 1518.0,
        "wage_adjustment_speed": 0.15,
    },
    "firms": {
        "sector_shares": {
            "INDUSTRIA": 0.30,
            "COMERCIO": 0.35,
            "SERVICOS": 0.35,
        },
        "pme_share": 0.85,
        "base_markup": 0.25,
        "initial_firm_cash_months_cost": 2.0,
        "initial_firm_inventory_months_sales": 1.0,
        "pme_credit_spread": 0.004,
        "large_credit_spread": 0.0015,
    },
    "fiscal_and_financial": {
        "income_tax_rate": 0.12,
        "consumption_tax_rate": 0.15,
        "payroll_tax_rate": 0.20,
        "base_interest_rate_monthly": 0.0085,
        "government_spending_monthly": 45000.0,
        "transfer_budget_monthly": 18000.0,
        "enable_external_sector": False,
    },
    "io_matrix": {
        "INDUSTRIA": {"INDUSTRIA": 0.22, "COMERCIO": 0.08, "SERVICOS": 0.12},
        "COMERCIO": {"INDUSTRIA": 0.18, "COMERCIO": 0.06, "SERVICOS": 0.10},
        "SERVICOS": {"INDUSTRIA": 0.08, "COMERCIO": 0.05, "SERVICOS": 0.14},
    },
    "scenarios": [
        {
            "scenario_id": "scn_baseline",
            "name": "Linha de Base",
            "overrides": {},
        }
    ],
}

PRESETS: dict[str, dict] = {
    "Linha de Base (Default)": copy.deepcopy(DEFAULT_SCENARIO),
    "Choque Salario Minimo": {
        **copy.deepcopy(DEFAULT_SCENARIO),
        "experiment_id": "exp_min_wage_shock_001",
        "experiment_name": "minimum_wage_shock",
        "is_baseline": False,
        "labor_market": {
            **copy.deepcopy(DEFAULT_SCENARIO["labor_market"]),
            "minimum_wage": 1750.0,
            "wage_adjustment_speed": 0.22,
            "base_informality_rate": 0.31,
        },
        "population": {
            **copy.deepcopy(DEFAULT_SCENARIO["population"]),
            "mpc_base": 0.76,
        },
    },
    "Consolidacao Fiscal": {
        **copy.deepcopy(DEFAULT_SCENARIO),
        "experiment_id": "exp_fiscal_consolidation_001",
        "experiment_name": "fiscal_consolidation",
        "is_baseline": False,
        "fiscal_and_financial": {
            **copy.deepcopy(DEFAULT_SCENARIO["fiscal_and_financial"]),
            "government_spending_monthly": 36000.0,
            "transfer_budget_monthly": 14000.0,
            "consumption_tax_rate": 0.14,
        },
    },
    "Gargalo Insumo-Produto": {
        **copy.deepcopy(DEFAULT_SCENARIO),
        "experiment_id": "exp_io_bottleneck_001",
        "experiment_name": "io_supply_bottleneck",
        "is_baseline": False,
        "firms": {
            **copy.deepcopy(DEFAULT_SCENARIO["firms"]),
            "base_markup": 0.30,
            "initial_firm_inventory_months_sales": 0.65,
        },
        "io_matrix": {
            "INDUSTRIA": {"INDUSTRIA": 0.28, "COMERCIO": 0.09, "SERVICOS": 0.12},
            "COMERCIO": {"INDUSTRIA": 0.24, "COMERCIO": 0.06, "SERVICOS": 0.10},
            "SERVICOS": {"INDUSTRIA": 0.12, "COMERCIO": 0.05, "SERVICOS": 0.14},
        },
    },
    "Aperto Credito & Pareto": {
        **copy.deepcopy(DEFAULT_SCENARIO),
        "experiment_id": "exp_credit_pareto_001",
        "experiment_name": "credit_pareto_stress",
        "is_baseline": False,
        "population": {
            **copy.deepcopy(DEFAULT_SCENARIO["population"]),
            "pareto_alpha": 1.85,
            "pareto_quantile_threshold": 0.80,
            "initial_household_cash_months_income": 0.90,
            "mpc_max": 0.98,
        },
        "firms": {
            **copy.deepcopy(DEFAULT_SCENARIO["firms"]),
            "pme_credit_spread": 0.011,
        },
        "fiscal_and_financial": {
            **copy.deepcopy(DEFAULT_SCENARIO["fiscal_and_financial"]),
            "base_interest_rate_monthly": 0.0135,
            "enable_external_sector": True,
        },
    },
}

OVERRIDABLE_SECTIONS = (
    "population",
    "labor_market",
    "firms",
    "fiscal_and_financial",
    "io_matrix",
)


def canonical_sha256(obj: dict) -> str:
    """Calcula hash SHA-256 canônico excluindo campos voláteis de carimbo de tempo."""
    sanitized = copy.deepcopy(obj)
    sanitized.pop("updated_at_utc", None)
    canonical = json.dumps(sanitized, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_dot_overrides(
    current: dict, base: dict, sections: tuple[str, ...] = OVERRIDABLE_SECTIONS
) -> dict[str, object]:
    """Calcula diferenças em notação de caminho pontuado (dot-path) entre current e base."""
    overrides: dict[str, object] = {}

    def _walk(cur_node: object, base_node: object, prefix: str) -> None:
        if isinstance(cur_node, dict) and isinstance(base_node, dict):
            all_keys = list(dict.fromkeys([*base_node.keys(), *cur_node.keys()]))
            for key in all_keys:
                next_prefix = f"{prefix}.{key}" if prefix else str(key)
                if key not in base_node:
                    overrides[next_prefix] = copy.deepcopy(cur_node[key])
                elif key not in cur_node:
                    overrides[next_prefix] = None
                else:
                    _walk(cur_node[key], base_node[key], next_prefix)
        else:
            if isinstance(cur_node, float) and isinstance(base_node, float):
                if abs(cur_node - base_node) > 1e-12:
                    overrides[prefix] = cur_node
            elif cur_node != base_node:
                overrides[prefix] = copy.deepcopy(cur_node)

    for sec in sections:
        if sec in current and sec in base:
            _walk(current[sec], base[sec], sec)

    return overrides


def write_json_atomic(target_path: Path, data: dict) -> None:
    """Escreve JSON de forma atômica via arquivo temporário no mesmo diretório."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(f"{target_path.suffix}.tmp")
    content = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(target_path)


class ScenarioAuditRepository:
    """Repositório SQLite para versionamento e auditoria de JSONs gerados."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS json_audit_history (
                    audit_id TEXT PRIMARY KEY,
                    artifact_type TEXT NOT NULL,
                    entity_key TEXT NOT NULL,
                    json_version INTEGER NOT NULL,
                    schema_version TEXT NOT NULL,
                    app_version TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    config_hash_sha256 TEXT NOT NULL,
                    previous_hash_sha256 TEXT,
                    is_valid INTEGER NOT NULL,
                    validation_warnings TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    actor_host TEXT NOT NULL,
                    actor_user TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_audit_entity_version
                ON json_audit_history (artifact_type, entity_key, json_version DESC)
                """
            )
            conn.commit()

    def get_latest_version_and_hash(
        self, artifact_type: str, entity_key: str
    ) -> tuple[int, str | None]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT json_version, config_hash_sha256
                FROM json_audit_history
                WHERE artifact_type = ? AND entity_key = ?
                ORDER BY json_version DESC
                LIMIT 1
                """,
                (artifact_type, entity_key),
            ).fetchone()
            if row is None:
                return 0, None
            return int(row["json_version"]), str(row["config_hash_sha256"])

    def record_artifact(
        self,
        *,
        artifact_type: str,
        entity_key: str,
        json_version: int,
        schema_version: str,
        file_path: str,
        config_hash_sha256: str,
        previous_hash_sha256: str | None,
        is_valid: bool,
        warnings: list[str],
        payload: dict,
    ) -> str:
        audit_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        actor_host = platform.node() or os.environ.get("COMPUTERNAME", "local-host")
        try:
            actor_user = getpass.getuser()
        except Exception:
            actor_user = os.environ.get("USERNAME", "unknown")

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO json_audit_history (
                    audit_id, artifact_type, entity_key, json_version,
                    schema_version, app_version, file_path,
                    config_hash_sha256, previous_hash_sha256,
                    is_valid, validation_warnings, created_at_utc,
                    actor_host, actor_user, payload_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    artifact_type,
                    entity_key,
                    json_version,
                    schema_version,
                    APP_VERSION,
                    file_path,
                    config_hash_sha256,
                    previous_hash_sha256,
                    1 if is_valid else 0,
                    json.dumps(warnings, ensure_ascii=False),
                    created_at,
                    actor_host,
                    actor_user,
                    json.dumps(payload, indent=2, ensure_ascii=False),
                ),
            )
            conn.commit()
        return audit_id

    def list_records(
        self, artifact_type: str = "ALL", search_query: str = ""
    ) -> list[dict]:
        clauses: list[str] = []
        params: list[object] = []

        if artifact_type != "ALL":
            clauses.append("artifact_type = ?")
            params.append(artifact_type)

        if search_query.strip():
            like = f"%{search_query.strip()}%"
            clauses.append(
                "(entity_key LIKE ? OR file_path LIKE ? OR config_hash_sha256 LIKE ? OR audit_id LIKE ?)"
            )
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT *
            FROM json_audit_history
            {where_sql}
            ORDER BY created_at_utc DESC, json_version DESC
        """
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]


class ScenarioBuilderApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title(f"ABM-SFC Scenario Studio v{APP_VERSION} — Configurador, Catálogo e Auditoria")
        self.geometry("1380x880")
        self.minsize(1100, 720)

        self.repo_root = Path(__file__).resolve().parent.parent
        default_catalog_path = self.repo_root / "configs" / "experiments" / "scenarios_catalog.json"
        default_db_path = self.repo_root / "data" / "audit" / "scenario_registry.db"
        self.audit_repo = ScenarioAuditRepository(default_db_path)

        self.reference_base: dict = copy.deepcopy(DEFAULT_SCENARIO)
        self.current_json_version: int = 1
        self.field_vars: dict[str, tk.Variable] = {}
        self.io_vars: dict[tuple[str, str], ctk.DoubleVar] = {}
        self.catalog_path_var = tk.StringVar(value=str(default_catalog_path))
        self.cat_id_var = tk.StringVar(value="scn_custom_shock")
        self.cat_name_var = tk.StringVar(value="Cenario Customizado")
        self.cat_category_var = tk.StringVar(value="custom_policy")
        self.cat_desc_var = tk.StringVar(
            value="Choque parametrizado interativamente sobre a linha de base."
        )
        self.history_filter_var = tk.StringVar(value="ALL")
        self.history_search_var = tk.StringVar(value="")
        self.history_records_by_id: dict[str, dict] = {}

        self._build_layout()
        self.load_data(DEFAULT_SCENARIO, sync_next_version=True)
        self.refresh_history_view()

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(1, weight=1)

        top_bar = ctk.CTkFrame(self, corner_radius=10)
        top_bar.grid(row=0, column=0, columnspan=2, padx=14, pady=(14, 8), sticky="ew")

        ctk.CTkLabel(
            top_bar,
            text=f"ABM + SFC Scenario Studio  ·  v{APP_VERSION}",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(side="left", padx=14, pady=10)

        ctk.CTkLabel(top_bar, text="Preset:", text_color="#94A3B8").pack(
            side="left", padx=(10, 4)
        )
        self.preset_combo = ctk.CTkComboBox(
            top_bar,
            values=list(PRESETS.keys()),
            command=self._on_preset_selected,
            width=200,
        )
        self.preset_combo.pack(side="left", padx=4)

        ctk.CTkButton(
            top_bar,
            text="Validar",
            command=self._validate_and_refresh,
            width=85,
            fg_color="#1E293B",
            hover_color="#334155",
        ).pack(side="right", padx=(6, 14), pady=10)

        ctk.CTkButton(
            top_bar,
            text="Atualizar Catálogo",
            command=self._save_to_catalog,
            width=140,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
        ).pack(side="right", padx=6, pady=10)

        ctk.CTkButton(
            top_bar,
            text="Salvar JSON",
            command=self._save_json,
            width=105,
            fg_color="#059669",
            hover_color="#047857",
        ).pack(side="right", padx=6, pady=10)

        ctk.CTkButton(
            top_bar,
            text="Carregar JSON",
            command=self._load_json_file,
            width=115,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
        ).pack(side="right", padx=6, pady=10)

        self.tabview = ctk.CTkTabview(self, corner_radius=10)
        self.tabview.grid(row=1, column=0, padx=(14, 7), pady=(0, 14), sticky="nsew")

        tab_exp = self.tabview.add("Experimento & Monte Carlo")
        tab_pop = self.tabview.add("Famílias & Trabalho")
        tab_firms = self.tabview.add("Firmas & IO Matrix")
        tab_fiscal = self.tabview.add("Fiscal, Crédito & Cenários")
        tab_catalog = self.tabview.add("Catálogo")
        tab_history = self.tabview.add("Histórico & Auditoria")

        self._build_experiment_tab(tab_exp)
        self._build_population_tab(tab_pop)
        self._build_firms_io_tab(tab_firms)
        self._build_fiscal_scenarios_tab(tab_fiscal)
        self._build_catalog_tab(tab_catalog)
        self._build_history_tab(tab_history)

        right_panel = ctk.CTkFrame(self, corner_radius=10)
        right_panel.grid(row=1, column=1, padx=(7, 14), pady=(0, 14), sticky="nsew")
        right_panel.grid_rowconfigure(2, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            right_panel,
            text="Diagnóstico de Regras e Versão",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=12, pady=(12, 4), sticky="w")

        self.status_box = ctk.CTkTextbox(
            right_panel, height=140, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.status_box.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="ew")

        ctk.CTkLabel(
            right_panel,
            text="Prévia do JSON Gerado",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=2, column=0, padx=12, pady=(4, 4), sticky="nw")

        self.json_preview = ctk.CTkTextbox(
            right_panel, font=ctk.CTkFont(family="Consolas", size=12)
        )
        self.json_preview.grid(row=2, column=0, padx=12, pady=(30, 12), sticky="nsew")

    def _add_labeled_entry(
        self, parent: ctk.CTkFrame, row: int, label: str, key: str, var_type: type
    ) -> None:
        ctk.CTkLabel(parent, text=label, anchor="w").grid(
            row=row, column=0, padx=12, pady=5, sticky="w"
        )
        var: tk.Variable
        if var_type is int:
            var = tk.IntVar()
        elif var_type is float:
            var = tk.DoubleVar()
        else:
            var = tk.StringVar()

        self.field_vars[key] = var
        entry = ctk.CTkEntry(parent, textvariable=var, width=220)
        entry.grid(row=row, column=1, padx=12, pady=5, sticky="e")
        entry.bind("<KeyRelease>", lambda _e: self._validate_and_refresh())

    def _add_labeled_slider(
        self,
        parent: ctk.CTkFrame,
        row: int,
        label: str,
        key: str,
        from_: float,
        to: float,
        step_decimals: int = 2,
    ) -> None:
        ctk.CTkLabel(parent, text=label, anchor="w").grid(
            row=row, column=0, padx=12, pady=5, sticky="w"
        )
        var = tk.DoubleVar()
        self.field_vars[key] = var

        sub = ctk.CTkFrame(parent, fg_color="transparent")
        sub.grid(row=row, column=1, padx=12, pady=5, sticky="e")

        val_lbl = ctk.CTkLabel(sub, text="0.00", width=56, text_color="#38BDF8")
        val_lbl.pack(side="right", padx=(6, 0))

        def _on_slide(v: float) -> None:
            val_lbl.configure(text=f"{v:.{step_decimals}f}")
            self._validate_and_refresh()

        var.trace_add(
            "write",
            lambda *_args: val_lbl.configure(
                text=f"{var.get():.{step_decimals}f}"
            ),
        )

        slider = ctk.CTkSlider(
            sub, from_=from_, to=to, variable=var, command=_on_slide, width=165
        )
        slider.pack(side="left")

    def _build_experiment_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_columnconfigure(1, weight=1)

        fields = [
            ("Schema Version", "schema_version", str),
            ("Experiment ID", "experiment_id", str),
            ("T0 ID", "t0_id", str),
            ("Experiment Name", "experiment_name", str),
            ("Baseline Scenario ID", "baseline_scenario_id", str),
            ("Seed T0", "seed_t0", int),
            ("Master Seed", "master_seed", int),
            ("Réplicas Monte Carlo (M)", "replicates_per_scenario", int),
            ("Horizonte (Meses)", "months", int),
            ("Intervalo Snapshots (Meses)", "snapshot_interval_months", int),
            ("Tolerância SFC (ex.: 1e-8)", "sfc_tolerance", float),
        ]
        for idx, (lbl, key, tp) in enumerate(fields):
            self._add_labeled_entry(parent, idx, lbl, key, tp)

        self.is_baseline_var = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            parent,
            text="Marcar como experimento de linha de base (is_baseline)",
            variable=self.is_baseline_var,
            command=self._validate_and_refresh,
        ).grid(row=len(fields), column=0, columnspan=2, padx=12, pady=10, sticky="w")

    def _build_population_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_columnconfigure(1, weight=1)

        self._add_labeled_entry(parent, 0, "Famílias (n_households)", "population.n_households", int)
        self._add_labeled_entry(parent, 1, "Firmas (n_firms)", "population.n_firms", int)
        self._add_labeled_slider(parent, 2, "Log-Normal mu", "population.income_lognormal_mu", 5.0, 11.0, 2)
        self._add_labeled_slider(parent, 3, "Log-Normal sigma", "population.income_lognormal_sigma", 0.1, 1.5, 2)
        self._add_labeled_slider(parent, 4, "Pareto alpha", "population.pareto_alpha", 1.1, 5.0, 2)
        self._add_labeled_slider(parent, 5, "Pareto Quantil Limiar", "population.pareto_quantile_threshold", 0.5, 0.99, 2)
        self._add_labeled_slider(parent, 6, "MPC Base", "population.mpc_base", 0.1, 1.0, 2)
        self._add_labeled_slider(parent, 7, "MPC Mínimo", "population.mpc_min", 0.05, 0.9, 2)
        self._add_labeled_slider(parent, 8, "MPC Máximo", "population.mpc_max", 0.2, 1.0, 2)
        self._add_labeled_slider(parent, 9, "Caixa Inicial Famílias (meses renda)", "population.initial_household_cash_months_income", 0.0, 6.0, 2)
        self._add_labeled_slider(parent, 10, "Razão Dívida/Renda Inicial", "population.initial_household_debt_ratio", 0.0, 1.5, 2)

        self._add_labeled_slider(parent, 11, "Desemprego Base", "labor_market.base_unemployment_rate", 0.0, 0.35, 2)
        self._add_labeled_slider(parent, 12, "Informalidade Base", "labor_market.base_informality_rate", 0.0, 0.80, 2)
        self._add_labeled_entry(parent, 13, "Salário Mínimo", "labor_market.minimum_wage", float)
        self._add_labeled_slider(parent, 14, "Velocidade Ajuste Salarial", "labor_market.wage_adjustment_speed", 0.01, 0.60, 2)

    def _build_firms_io_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_columnconfigure(1, weight=1)

        self._add_labeled_slider(parent, 0, "Participação Setor INDÚSTRIA", "firms.sector_shares.INDUSTRIA", 0.0, 1.0, 2)
        self._add_labeled_slider(parent, 1, "Participação Setor COMÉRCIO", "firms.sector_shares.COMERCIO", 0.0, 1.0, 2)
        self._add_labeled_slider(parent, 2, "Participação Setor SERVIÇOS", "firms.sector_shares.SERVICOS", 0.0, 1.0, 2)
        self._add_labeled_slider(parent, 3, "Proporção de PMEs (pme_share)", "firms.pme_share", 0.0, 1.0, 2)
        self._add_labeled_slider(parent, 4, "Mark-up Base", "firms.base_markup", 0.0, 0.80, 2)
        self._add_labeled_slider(parent, 5, "Caixa Inicial Firmas (meses custo)", "firms.initial_firm_cash_months_cost", 0.0, 8.0, 2)
        self._add_labeled_slider(parent, 6, "Estoque Inicial (meses vendas)", "firms.initial_firm_inventory_months_sales", 0.0, 6.0, 2)
        self._add_labeled_slider(parent, 7, "Spread Crédito PME (a.m.)", "firms.pme_credit_spread", 0.0, 0.03, 4)
        self._add_labeled_slider(parent, 8, "Spread Crédito GRANDE (a.m.)", "firms.large_credit_spread", 0.0, 0.03, 4)

        io_frame = ctk.CTkFrame(parent, corner_radius=8)
        io_frame.grid(row=9, column=0, columnspan=2, padx=12, pady=10, sticky="ew")
        ctk.CTkLabel(
            io_frame,
            text="Matriz Insumo-Produto (io_matrix: linha = comprador/setor, coluna = insumo)",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=0, column=0, columnspan=4, padx=8, pady=(8, 4), sticky="w")

        sectors = ["INDUSTRIA", "COMERCIO", "SERVICOS"]
        for c_idx, col_sec in enumerate(sectors, start=1):
            ctk.CTkLabel(io_frame, text=col_sec, text_color="#94A3B8").grid(
                row=1, column=c_idx, padx=6, pady=4
            )

        for r_idx, row_sec in enumerate(sectors, start=2):
            ctk.CTkLabel(io_frame, text=row_sec, anchor="w").grid(
                row=r_idx, column=0, padx=8, pady=4, sticky="w"
            )
            for c_idx, col_sec in enumerate(sectors, start=1):
                var = ctk.DoubleVar(value=0.0)
                self.io_vars[(row_sec, col_sec)] = var
                ent = ctk.CTkEntry(io_frame, textvariable=var, width=85)
                ent.grid(row=r_idx, column=c_idx, padx=6, pady=4)
                ent.bind("<KeyRelease>", lambda _e: self._validate_and_refresh())

    def _build_fiscal_scenarios_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_columnconfigure(1, weight=1)

        self._add_labeled_slider(parent, 0, "Alíquota Imposto de Renda", "fiscal_and_financial.income_tax_rate", 0.0, 0.50, 2)
        self._add_labeled_slider(parent, 1, "Alíquota Imposto Consumo", "fiscal_and_financial.consumption_tax_rate", 0.0, 0.40, 2)
        self._add_labeled_slider(parent, 2, "Alíquota Encargos Folha", "fiscal_and_financial.payroll_tax_rate", 0.0, 0.50, 2)
        self._add_labeled_slider(parent, 3, "Taxa Juros Mensal Base", "fiscal_and_financial.base_interest_rate_monthly", 0.0, 0.04, 4)
        self._add_labeled_entry(parent, 4, "Gasto Público Mensal", "fiscal_and_financial.government_spending_monthly", float)
        self._add_labeled_entry(parent, 5, "Orçamento Transferências Mensal", "fiscal_and_financial.transfer_budget_monthly", float)

        self.external_sector_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            parent,
            text="Habilitar setor externo (enable_external_sector)",
            variable=self.external_sector_var,
            command=self._validate_and_refresh,
        ).grid(row=6, column=0, columnspan=2, padx=12, pady=8, sticky="w")

        ctk.CTkLabel(
            parent,
            text="Overrides de Cenários na Grade (JSON array)",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=7, column=0, columnspan=2, padx=12, pady=(8, 4), sticky="w")

        self.scenarios_text = ctk.CTkTextbox(
            parent, height=150, font=ctk.CTkFont(family="Consolas", size=11)
        )
        self.scenarios_text.grid(row=8, column=0, columnspan=2, padx=12, pady=(0, 10), sticky="ew")
        self.scenarios_text.bind("<KeyRelease>", lambda _e: self._validate_and_refresh())

    def _build_catalog_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            parent,
            text="Publicação e Atualização em scenarios_catalog.json",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, columnspan=3, padx=12, pady=(12, 6), sticky="w")

        ctk.CTkLabel(parent, text="Arquivo do Catálogo", anchor="w").grid(
            row=1, column=0, padx=12, pady=6, sticky="w"
        )
        ctk.CTkEntry(parent, textvariable=self.catalog_path_var).grid(
            row=1, column=1, padx=6, pady=6, sticky="ew"
        )
        ctk.CTkButton(
            parent,
            text="Escolher...",
            width=95,
            command=self._choose_catalog_file,
            fg_color="#1E293B",
            hover_color="#334155",
        ).grid(row=1, column=2, padx=(4, 12), pady=6)

        catalog_fields = [
            ("Scenario ID", self.cat_id_var),
            ("Nome do Cenário", self.cat_name_var),
            ("Categoria (category)", self.cat_category_var),
            ("Descrição (description)", self.cat_desc_var),
        ]
        for idx, (lbl, var) in enumerate(catalog_fields, start=2):
            ctk.CTkLabel(parent, text=lbl, anchor="w").grid(
                row=idx, column=0, padx=12, pady=6, sticky="w"
            )
            ent = ctk.CTkEntry(parent, textvariable=var)
            ent.grid(row=idx, column=1, columnspan=2, padx=12, pady=6, sticky="ew")
            ent.bind("<KeyRelease>", lambda _e: self._validate_and_refresh())

        btn_row = ctk.CTkFrame(parent, fg_color="transparent")
        btn_row.grid(row=6, column=0, columnspan=3, padx=12, pady=12, sticky="ew")

        ctk.CTkButton(
            btn_row,
            text="Definir Base Atual como Referência",
            command=self._set_current_as_reference_base,
            fg_color="#334155",
            hover_color="#475569",
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text="Salvar / Atualizar no Catálogo",
            command=self._save_to_catalog,
            fg_color="#7C3AED",
            hover_color="#6D28D9",
        ).pack(side="left")

        ctk.CTkLabel(
            parent,
            text="Prévia da Entrada no Catálogo (com versão controlada pela aplicação):",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=7, column=0, columnspan=3, padx=12, pady=(8, 4), sticky="w")

        self.catalog_entry_preview = ctk.CTkTextbox(
            parent, height=190, font=ctk.CTkFont(family="Consolas", size=11)
        )
        self.catalog_entry_preview.grid(
            row=8, column=0, columnspan=3, padx=12, pady=(0, 12), sticky="nsew"
        )
        parent.grid_rowconfigure(8, weight=1)

    def _build_history_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)
        parent.grid_rowconfigure(4, weight=1)

        ctk.CTkLabel(
            parent,
            text="Histórico de JSONs Gerados e Campos de Auditoria (SQLite)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, padx=12, pady=(10, 4), sticky="w")

        filter_bar = ctk.CTkFrame(parent, fg_color="transparent")
        filter_bar.grid(row=1, column=0, padx=12, pady=(0, 6), sticky="ew")

        ctk.CTkComboBox(
            filter_bar,
            values=["ALL", "scenario_config", "catalog_entry"],
            variable=self.history_filter_var,
            command=lambda _v: self.refresh_history_view(),
            width=165,
        ).pack(side="left", padx=(0, 8))

        search_entry = ctk.CTkEntry(
            filter_bar,
            textvariable=self.history_search_var,
            placeholder_text="Filtrar por entidade, arquivo ou hash...",
            width=240,
        )
        search_entry.pack(side="left", padx=(0, 8))
        search_entry.bind("<KeyRelease>", lambda _e: self.refresh_history_view())

        ctk.CTkButton(
            filter_bar,
            text="Atualizar",
            width=90,
            command=self.refresh_history_view,
            fg_color="#1E293B",
            hover_color="#334155",
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            filter_bar,
            text="Carregar Versão no Editor",
            width=165,
            command=self._restore_selected_history_version,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
        ).pack(side="right")

        tree_frame = ctk.CTkFrame(parent)
        tree_frame.grid(row=2, column=0, padx=12, pady=(0, 6), sticky="nsew")
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

        columns = ("tipo", "entidade", "ver", "app_ver", "valido", "criado_utc", "hash12")
        self.history_tree = ttk.Treeview(
            tree_frame, columns=columns, show="headings", height=8
        )
        headers = {
            "tipo": "Tipo",
            "entidade": "Entidade",
            "ver": "vJSON",
            "app_ver": "App",
            "valido": "Válido",
            "criado_utc": "Data/Hora UTC",
            "hash12": "SHA-256",
        }
        widths = {
            "tipo": 115,
            "entidade": 180,
            "ver": 55,
            "app_ver": 65,
            "valido": 65,
            "criado_utc": 175,
            "hash12": 110,
        }
        for col in columns:
            self.history_tree.heading(col, text=headers[col])
            self.history_tree.column(col, width=widths[col], anchor="w")

        self.history_tree.grid(row=0, column=0, sticky="nsew")
        self.history_tree.bind("<<TreeviewSelect>>", lambda _e: self._on_history_row_selected())

        ctk.CTkLabel(
            parent,
            text="Detalhes de Auditoria e Payload da Versão Selecionada:",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=3, column=0, padx=12, pady=(4, 2), sticky="w")

        self.history_detail_box = ctk.CTkTextbox(
            parent, height=160, font=ctk.CTkFont(family="Consolas", size=11)
        )
        self.history_detail_box.grid(row=4, column=0, padx=12, pady=(0, 10), sticky="nsew")

    def _choose_catalog_file(self) -> None:
        selected = filedialog.asksaveasfilename(
            title="Selecionar scenarios_catalog.json",
            initialfile="scenarios_catalog.json",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if selected:
            self.catalog_path_var.set(selected)
            self._validate_and_refresh()

    def _set_current_as_reference_base(self) -> None:
        payload, _ = self.build_payload()
        self.reference_base = copy.deepcopy(payload)
        self._validate_and_refresh()
        messagebox.showinfo(
            "Base Atualizada",
            "A configuração atual foi definida como referência para calcular os overrides do catálogo.",
        )

    def _next_version_for(self, artifact_type: str, entity_key: str) -> tuple[int, str | None]:
        latest_ver, latest_hash = self.audit_repo.get_latest_version_and_hash(
            artifact_type, entity_key
        )
        return latest_ver + 1, latest_hash

    def build_catalog_entry(self, payload: dict, json_version: int | None = None) -> dict:
        cat_id = self.cat_id_var.get().strip() or "scn_custom"
        ver = (
            json_version
            if json_version is not None
            else self.audit_repo.get_latest_version_and_hash("catalog_entry", cat_id)[0] + 1
        )
        overrides = compute_dot_overrides(payload, self.reference_base)
        return {
            "scenario_id": cat_id,
            "name": self.cat_name_var.get().strip() or "Cenário Customizado",
            "category": self.cat_category_var.get().strip() or "custom",
            "description": self.cat_desc_var.get().strip() or "",
            "app_version": APP_VERSION,
            "json_version": ver,
            "overrides": overrides,
        }

    def _save_to_catalog(self) -> None:
        payload, errors = self.build_payload()
        if errors:
            proceed = messagebox.askyesno(
                "Avisos de Validação",
                "Há avisos de validação na configuração:\n\n"
                + "\n".join(errors)
                + "\n\nDeseja atualizar o catálogo mesmo assim?",
            )
            if not proceed:
                return

        cat_id = self.cat_id_var.get().strip()
        if not cat_id:
            messagebox.showerror("Erro", "Informe um 'scenario_id' válido para o catálogo.")
            return

        next_ver, prev_hash = self._next_version_for("catalog_entry", cat_id)
        entry = self.build_catalog_entry(payload, json_version=next_ver)
        entry["config_hash_sha256"] = canonical_sha256(entry)
        entry["previous_hash_sha256"] = prev_hash
        entry["updated_at_utc"] = datetime.now(timezone.utc).isoformat()

        cat_path = Path(self.catalog_path_var.get().strip())
        if cat_path.exists():
            try:
                existing = json.loads(cat_path.read_text(encoding="utf-8"))
                if not isinstance(existing, dict) or not isinstance(
                    existing.get("scenarios_catalog"), list
                ):
                    raise ValueError("Estrutura esperada: {'scenarios_catalog': [...]}")
                catalog_doc = existing
            except Exception as exc:
                messagebox.showerror(
                    "Erro no Catálogo",
                    f"Não foi possível ler o catálogo existente:\n{exc}",
                )
                return
        else:
            catalog_doc = {
                "catalog_version": "1.1.0",
                "compatible_schema_version": payload.get("schema_version", "2.0.0"),
                "scenarios_catalog": [],
            }

        items: list[dict] = catalog_doc["scenarios_catalog"]
        replaced = False
        for idx, item in enumerate(items):
            if isinstance(item, dict) and item.get("scenario_id") == entry["scenario_id"]:
                items[idx] = entry
                replaced = True
                break
        if not replaced:
            items.append(entry)

        catalog_doc["app_version"] = APP_VERSION
        catalog_doc["compatible_schema_version"] = payload.get(
            "schema_version", catalog_doc.get("compatible_schema_version", "2.0.0")
        )
        catalog_doc["updated_at_utc"] = entry["updated_at_utc"]

        try:
            write_json_atomic(cat_path, catalog_doc)
            audit_id = self.audit_repo.record_artifact(
                artifact_type="catalog_entry",
                entity_key=cat_id,
                json_version=next_ver,
                schema_version=str(payload.get("schema_version", "2.0.0")),
                file_path=str(cat_path),
                config_hash_sha256=entry["config_hash_sha256"],
                previous_hash_sha256=prev_hash,
                is_valid=len(errors) == 0,
                warnings=errors,
                payload=entry,
            )
        except Exception as exc:
            messagebox.showerror("Erro ao Salvar", f"Falha ao gravar catálogo/auditoria:\n{exc}")
            return

        self.refresh_history_view()
        action_label = "atualizado" if replaced else "adicionado"
        messagebox.showinfo(
            "Catálogo Versionado e Auditado",
            f"Cenário '{cat_id}' {action_label} na versão v{next_ver}.\n"
            f"Audit ID: {audit_id[:8]}...\n"
            f"Arquivo: {cat_path}",
        )

    def load_data(self, data: dict, sync_next_version: bool = False) -> None:
        exp_id = str(data.get("experiment_id", "exp_custom")).strip() or "exp_custom"
        if sync_next_version:
            latest_ver, _ = self.audit_repo.get_latest_version_and_hash(
                "scenario_config", exp_id
            )
            self.current_json_version = latest_ver + 1
        else:
            self.current_json_version = int(data.get("json_version") or 1)

        flat_map = {
            "schema_version": data.get("schema_version", "2.0.0"),
            "experiment_id": exp_id,
            "t0_id": data.get("t0_id", ""),
            "experiment_name": data.get("experiment_name", ""),
            "baseline_scenario_id": data.get("baseline_scenario_id", "scn_baseline"),
            "seed_t0": data.get("seed_t0", 42),
            "master_seed": data.get("master_seed", 20261201),
            "replicates_per_scenario": data.get("replicates_per_scenario", 30),
            "months": data.get("months", 24),
            "snapshot_interval_months": data.get("snapshot_interval_months", 3),
            "sfc_tolerance": data.get("sfc_tolerance", 1e-8),
        }

        for section in ("population", "labor_market", "fiscal_and_financial"):
            sec_obj = data.get(section, {})
            for k, v in sec_obj.items():
                flat_map[f"{section}.{k}"] = v

        firms_obj = data.get("firms", {})
        for k, v in firms_obj.items():
            if k == "sector_shares" and isinstance(v, dict):
                for sec_name, share_val in v.items():
                    flat_map[f"firms.sector_shares.{sec_name}"] = share_val
            else:
                flat_map[f"firms.{k}"] = v

        for key, var in self.field_vars.items():
            if key in flat_map:
                var.set(flat_map[key])

        self.is_baseline_var.set(bool(data.get("is_baseline", True)))
        self.external_sector_var.set(
            bool(data.get("fiscal_and_financial", {}).get("enable_external_sector", False))
        )

        io_mat = data.get("io_matrix", {})
        for (r_sec, c_sec), var in self.io_vars.items():
            var.set(float(io_mat.get(r_sec, {}).get(c_sec, 0.0)))

        self.scenarios_text.delete("1.0", "end")
        self.scenarios_text.insert(
            "1.0", json.dumps(data.get("scenarios", []), indent=2, ensure_ascii=False)
        )
        self._validate_and_refresh()

    def build_payload(self, json_version: int | None = None) -> tuple[dict, list[str]]:
        errors: list[str] = []

        def _get_num(key: str, num_type: type) -> float | int:
            raw = self.field_vars[key].get()
            try:
                return num_type(raw)
            except (ValueError, tk.TclError):
                errors.append(f"Valor inválido para '{key}'.")
                return 0 if num_type is int else 0.0

        sec_shares = {
            "INDUSTRIA": float(_get_num("firms.sector_shares.INDUSTRIA", float)),
            "COMERCIO": float(_get_num("firms.sector_shares.COMERCIO", float)),
            "SERVICOS": float(_get_num("firms.sector_shares.SERVICOS", float)),
        }
        share_sum = sum(sec_shares.values())
        if abs(share_sum - 1.0) > 1e-6:
            errors.append(f"Soma de sector_shares = {share_sum:.3f} (ideal: 1.000).")

        mpc_min = float(_get_num("population.mpc_min", float))
        mpc_base = float(_get_num("population.mpc_base", float))
        mpc_max = float(_get_num("population.mpc_max", float))
        if not (0.0 < mpc_min <= mpc_base <= mpc_max <= 1.0):
            errors.append("MPC deve satisfazer 0 < mpc_min <= mpc_base <= mpc_max <= 1.0.")

        sfc_tol = float(_get_num("sfc_tolerance", float))
        if sfc_tol <= 0.0 or sfc_tol > 1e-6:
            errors.append("sfc_tolerance deve ser positiva e <= 1e-6 (ex.: 1e-8).")

        io_matrix: dict[str, dict[str, float]] = {}
        for r_sec in ("INDUSTRIA", "COMERCIO", "SERVICOS"):
            io_matrix[r_sec] = {}
            row_sum = 0.0
            for c_sec in ("INDUSTRIA", "COMERCIO", "SERVICOS"):
                try:
                    val = float(self.io_vars[(r_sec, c_sec)].get())
                except (ValueError, tk.TclError):
                    errors.append(f"IO matrix [{r_sec}][{c_sec}] inválido.")
                    val = 0.0
                if val < 0.0:
                    errors.append(f"IO matrix [{r_sec}][{c_sec}] não pode ser negativo.")
                io_matrix[r_sec][c_sec] = round(val, 6)
                row_sum += val
            if row_sum >= 1.0:
                errors.append(f"Soma de insumos em {r_sec} ({row_sum:.2f}) >= 1.0.")

        try:
            scenarios_list = json.loads(self.scenarios_text.get("1.0", "end"))
            if not isinstance(scenarios_list, list):
                errors.append("Campo 'scenarios' deve ser uma lista JSON.")
                scenarios_list = []
        except json.JSONDecodeError as exc:
            errors.append(f"JSON de cenários inválido: {exc}")
            scenarios_list = []

        exp_id = str(self.field_vars["experiment_id"].get()).strip() or "exp_custom"
        ver = json_version if json_version is not None else self.current_json_version

        payload = {
            "schema_version": str(self.field_vars["schema_version"].get()).strip(),
            "app_version": APP_VERSION,
            "json_version": ver,
            "experiment_id": exp_id,
            "t0_id": str(self.field_vars["t0_id"].get()).strip(),
            "experiment_name": str(self.field_vars["experiment_name"].get()).strip(),
            "is_baseline": bool(self.is_baseline_var.get()),
            "baseline_scenario_id": str(self.field_vars["baseline_scenario_id"].get()).strip(),
            "seed_t0": int(_get_num("seed_t0", int)),
            "master_seed": int(_get_num("master_seed", int)),
            "replicates_per_scenario": int(_get_num("replicates_per_scenario", int)),
            "months": int(_get_num("months", int)),
            "snapshot_interval_months": int(_get_num("snapshot_interval_months", int)),
            "sfc_tolerance": sfc_tol,
            "population": {
                "n_households": int(_get_num("population.n_households", int)),
                "n_firms": int(_get_num("population.n_firms", int)),
                "income_lognormal_mu": float(_get_num("population.income_lognormal_mu", float)),
                "income_lognormal_sigma": float(_get_num("population.income_lognormal_sigma", float)),
                "pareto_alpha": float(_get_num("population.pareto_alpha", float)),
                "pareto_quantile_threshold": float(_get_num("population.pareto_quantile_threshold", float)),
                "mpc_base": mpc_base,
                "mpc_min": mpc_min,
                "mpc_max": mpc_max,
                "initial_household_cash_months_income": float(
                    _get_num("population.initial_household_cash_months_income", float)
                ),
                "initial_household_debt_ratio": float(
                    _get_num("population.initial_household_debt_ratio", float)
                ),
            },
            "labor_market": {
                "base_unemployment_rate": float(_get_num("labor_market.base_unemployment_rate", float)),
                "base_informality_rate": float(_get_num("labor_market.base_informality_rate", float)),
                "minimum_wage": float(_get_num("labor_market.minimum_wage", float)),
                "wage_adjustment_speed": float(_get_num("labor_market.wage_adjustment_speed", float)),
            },
            "firms": {
                "sector_shares": {k: round(v, 4) for k, v in sec_shares.items()},
                "pme_share": float(_get_num("firms.pme_share", float)),
                "base_markup": float(_get_num("firms.base_markup", float)),
                "initial_firm_cash_months_cost": float(
                    _get_num("firms.initial_firm_cash_months_cost", float)
                ),
                "initial_firm_inventory_months_sales": float(
                    _get_num("firms.initial_firm_inventory_months_sales", float)
                ),
                "pme_credit_spread": float(_get_num("firms.pme_credit_spread", float)),
                "large_credit_spread": float(_get_num("firms.large_credit_spread", float)),
            },
            "fiscal_and_financial": {
                "income_tax_rate": float(_get_num("fiscal_and_financial.income_tax_rate", float)),
                "consumption_tax_rate": float(_get_num("fiscal_and_financial.consumption_tax_rate", float)),
                "payroll_tax_rate": float(_get_num("fiscal_and_financial.payroll_tax_rate", float)),
                "base_interest_rate_monthly": float(
                    _get_num("fiscal_and_financial.base_interest_rate_monthly", float)
                ),
                "government_spending_monthly": float(
                    _get_num("fiscal_and_financial.government_spending_monthly", float)
                ),
                "transfer_budget_monthly": float(
                    _get_num("fiscal_and_financial.transfer_budget_monthly", float)
                ),
                "enable_external_sector": bool(self.external_sector_var.get()),
            },
            "io_matrix": io_matrix,
            "scenarios": scenarios_list,
        }
        payload["config_hash_sha256"] = canonical_sha256(payload)
        return payload, errors

    def _validate_and_refresh(self) -> None:
        payload, errors = self.build_payload()
        cat_entry = self.build_catalog_entry(payload)

        self.status_box.delete("1.0", "end")
        header_line = (
            f"App v{APP_VERSION} · JSON v{payload['json_version']} · "
            f"Hash {payload['config_hash_sha256'][:12]}...\n"
        )
        if not errors:
            self.status_box.insert(
                "1.0",
                header_line
                + "✔ Configuração válida e coerente com as regras de domínio.\n"
                + f"• Famílias: {payload['population']['n_households']} | Firmas: {payload['population']['n_firms']}\n"
                + f"• Horizonte: {payload['months']} meses | Réplicas (M): {payload['replicates_per_scenario']}\n"
                + f"• Overrides catálogo: {len(cat_entry['overrides'])}",
            )
        else:
            msg = header_line + "⚠ Avisos / Inconsistências detectadas:\n" + "\n".join(
                f"• {e}" for e in errors
            )
            self.status_box.insert("1.0", msg)

        self.json_preview.delete("1.0", "end")
        self.json_preview.insert(
            "1.0", json.dumps(payload, indent=2, ensure_ascii=False)
        )

        if hasattr(self, "catalog_entry_preview"):
            self.catalog_entry_preview.delete("1.0", "end")
            self.catalog_entry_preview.insert(
                "1.0", json.dumps(cat_entry, indent=2, ensure_ascii=False)
            )

    def _on_preset_selected(self, choice: str) -> None:
        preset = PRESETS.get(choice)
        if preset:
            self.load_data(copy.deepcopy(preset), sync_next_version=True)

    def _save_json(self) -> None:
        draft_payload, errors = self.build_payload()
        if errors:
            proceed = messagebox.askyesno(
                "Avisos de Validação",
                "Há avisos de validação:\n\n"
                + "\n".join(errors)
                + "\n\nDeseja salvar o arquivo JSON mesmo assim?",
            )
            if not proceed:
                return

        exp_id = draft_payload["experiment_id"]
        next_ver, prev_hash = self._next_version_for("scenario_config", exp_id)
        final_payload, _ = self.build_payload(json_version=next_ver)
        final_payload["previous_hash_sha256"] = prev_hash
        final_payload["updated_at_utc"] = datetime.now(timezone.utc).isoformat()
        final_payload["config_hash_sha256"] = canonical_sha256(final_payload)

        default_name = (
            f"{final_payload.get('experiment_name') or exp_id}_v{next_ver}.json"
        )
        file_path = filedialog.asksaveasfilename(
            title="Salvar Configuração de Cenário",
            initialfile=default_name,
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if not file_path:
            return

        try:
            write_json_atomic(Path(file_path), final_payload)
            audit_id = self.audit_repo.record_artifact(
                artifact_type="scenario_config",
                entity_key=exp_id,
                json_version=next_ver,
                schema_version=str(final_payload.get("schema_version", "2.0.0")),
                file_path=file_path,
                config_hash_sha256=final_payload["config_hash_sha256"],
                previous_hash_sha256=prev_hash,
                is_valid=len(errors) == 0,
                warnings=errors,
                payload=final_payload,
            )
        except Exception as exc:
            messagebox.showerror("Erro ao Salvar", f"Falha ao gravar arquivo/auditoria:\n{exc}")
            return

        self.current_json_version = next_ver + 1
        self._validate_and_refresh()
        self.refresh_history_view()
        messagebox.showinfo(
            "Salvo e Auditado",
            f"Arquivo salvo na versão v{next_ver} (App v{APP_VERSION}).\n"
            f"Audit ID: {audit_id[:8]}...\n"
            f"SHA-256: {final_payload['config_hash_sha256'][:16]}...",
        )

    def _load_json_file(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Carregar Cenário JSON",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if file_path:
            try:
                loaded = json.loads(Path(file_path).read_text(encoding="utf-8"))
                self.load_data(loaded, sync_next_version=True)
            except Exception as exc:
                messagebox.showerror("Erro ao Carregar", f"Falha ao ler JSON:\n{exc}")

    def refresh_history_view(self) -> None:
        if not hasattr(self, "history_tree"):
            return
        for row_id in self.history_tree.get_children():
            self.history_tree.delete(row_id)
        self.history_records_by_id.clear()

        records = self.audit_repo.list_records(
            artifact_type=self.history_filter_var.get(),
            search_query=self.history_search_var.get(),
        )
        for rec in records:
            aid = rec["audit_id"]
            self.history_records_by_id[aid] = rec
            self.history_tree.insert(
                "",
                "end",
                iid=aid,
                values=(
                    rec["artifact_type"],
                    rec["entity_key"],
                    f"v{rec['json_version']}",
                    rec["app_version"],
                    "SIM" if rec["is_valid"] else "NÃO",
                    rec["created_at_utc"][:19].replace("T", " "),
                    rec["config_hash_sha256"][:12],
                ),
            )

    def _on_history_row_selected(self) -> None:
        sel = self.history_tree.selection()
        if not sel:
            return
        rec = self.history_records_by_id.get(sel[0])
        if not rec:
            return

        audit_meta = (
            f"Audit ID       : {rec['audit_id']}\n"
            f"Tipo / Entidade: {rec['artifact_type']} · {rec['entity_key']}\n"
            f"Versões        : json_version=v{rec['json_version']} | app={rec['app_version']} | schema={rec['schema_version']}\n"
            f"Autor / Host   : {rec['actor_user']}@{rec['actor_host']} em {rec['created_at_utc']}\n"
            f"Arquivo        : {rec['file_path']}\n"
            f"SHA-256 Atual  : {rec['config_hash_sha256']}\n"
            f"SHA-256 Anterior: {rec['previous_hash_sha256'] or 'N/A (primeira versão)'}\n"
            f"Válido / Avisos: {'SIM' if rec['is_valid'] else 'NÃO'} · {rec['validation_warnings']}\n"
            + "-" * 72
            + "\n"
            + rec["payload_json"]
        )
        self.history_detail_box.delete("1.0", "end")
        self.history_detail_box.insert("1.0", audit_meta)

    def _restore_selected_history_version(self) -> None:
        sel = self.history_tree.selection()
        if not sel:
            messagebox.showwarning("Seleção", "Selecione uma versão no histórico para carregar.")
            return
        rec = self.history_records_by_id.get(sel[0])
        if not rec:
            return
        try:
            payload = json.loads(rec["payload_json"])
            if rec["artifact_type"] == "scenario_config":
                self.load_data(payload, sync_next_version=True)
                self.tabview.set("Experimento & Monte Carlo")
                messagebox.showinfo(
                    "Versão Carregada",
                    f"Configuração v{rec['json_version']} de '{rec['entity_key']}' carregada no editor.",
                )
            else:
                self.cat_id_var.set(str(payload.get("scenario_id", rec["entity_key"])))
                self.cat_name_var.set(str(payload.get("name", "")))
                self.cat_category_var.set(str(payload.get("category", "")))
                self.cat_desc_var.set(str(payload.get("description", "")))
                self.tabview.set("Catálogo")
                self._validate_and_refresh()
                messagebox.showinfo(
                    "Entrada Carregada",
                    f"Metadados da entrada v{rec['json_version']} de '{rec['entity_key']}' carregados na aba Catálogo.",
                )
        except Exception as exc:
            messagebox.showerror("Erro ao Restaurar", f"Falha ao carregar versão:\n{exc}")


if __name__ == "__main__":
    app = ScenarioBuilderApp()
    app.mainloop()