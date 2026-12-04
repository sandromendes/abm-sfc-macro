# abm-sfc-macro — Ecossistema Híbrido ABM + SFC

Plataforma modular de simulação macroeconômica baseada em agentes (**ABM**) acoplada a contabilidade consistente de estoques e fluxos (**SFC**), matriz insumo-produto setorial, orquestração estocástica de Monte Carlo, persistência colunar em **Apache Parquet**, consulta analítica **OLAP** via **DuckDB**, redes neurais informadas pela economia (**EINNs** em PyTorch) e agentes de análise via **LLM local** (Ollama).

Projetado para rigor acadêmico, reprodutibilidade determinística via sementes isoladas e alta performance computacional, o ecossistema separa estritamente geração de estado inicial ($t_0$), execução mensal em memória principal ($t_1 \to t_N$), persistência incremental em *streaming* e exploração analítica multidirecional.

---

## Arquitetura e Módulos Principais

| Módulo / Camada | Caminho | Responsabilidade Central | Garantias e Contratos |
| --- | --- | --- | --- |
| **1. `scenario-generator**` | `services/scenario-generator` | Síntese determinística do estado inicial ($t_0$): famílias com renda Log-Normal + Pareto, $\text{MPC}_h$, informalidade; firmas por porte (`PME` / `GRANDE`) e setor (`INDUSTRIA`, `COMERCIO`, `SERVICOS`); parâmetros fiscais/monetários e matriz insumo-produto. | Validação estrita com `Pydantic v2`, `np.random.Generator` semeado por `seed_t0`, escrita atômica de `config.json`, `agents_t0.parquet`, `households_t0.parquet` e `firms_t0.parquet`. |
| **2. `economic-engine**` | `services/economic-engine` | Motor mensal ($t_1 \to t_N$) inteiramente em memória RAM: dinâmica de agentes, mercados de trabalho e bens/insumos, transmissão insumo-produto, decomposição de efeitos ($\Delta \mathbf{y}_{\text{direto}}, \Delta \mathbf{y}_{\text{indireto}}, \Delta \mathbf{y}_{\text{induzido}}$) e auditoria contábil via `SFC_Ledger`. | **Zero I/O de disco no laço mensal**; sem dependências de API, OLAP, PyTorch ou Ollama; fechamento contábil de soma zero (` |
| **3. `economic-scenario**` | `services/economic-scenario` | Orquestração paralela de grades paramétricas (`ParamSweep`) e réplicas estocásticas de Monte Carlo ($M$ sementes) sobre o motor em memória. | Derivação determinística via `numpy.random.SeedSequence`, isolamento de processos e gravação incremental em *streaming* (`ParquetWriter`) de `metadata.json`, `metrics.parquet` e `snapshots.parquet`. |
| **4. `economic-explorer**` | `services/economic-explorer` | Consulta OLAP vetorizada via `DuckDB` diretamente sobre arquivos Parquet, exposta por `FastAPI` e visualizada em `React` + `TypeScript` + `Tailwind CSS` (`MonteCarloChart`, `PolicyImpactPanel`, `SFCBalanceView`). | Leitura filtrada e projeção de colunas sem carregar trajetórias completas de Monte Carlo na RAM; quantis empíricos ($P_{10}, P_{50}, P_{90}$) e auditoria SFC. |
| **5. `einn-surrogate` & `llm-analyst**` | `services/einn-surrogate`, `services/llm-analyst` | Redes neurais em `PyTorch` com penalização contábil e intersetorial na função de perda; tradução estruturada de políticas e síntese qualitativa via `Ollama` local (*offline-first*). | Isolamento estrito do motor numérico: LLMs não alteram diretamente saldos ou equações em execução e todas as saídas passam por validação de schema. |

---

## Contratos de Dados e Artefatos

O intercâmbio entre estágios é regido por schemas tipados em `libs/contracts/` e documentados em `docs/architecture/contracts.md`:

* **Estado Inicial ($t_0$ — `data/t0/<t0_id>/`):** `config.json` (com `seed_t0` e hash SHA-256 canônico), `agents_t0.parquet`, `households_t0.parquet` e `firms_t0.parquet`.
* **Resultados de Experimento (`data/results/<experiment_id>/`):** `metadata.json` (`master_seed`, `seed_map`, grade de cenários, `sfc_max_abs_imbalance`), `metrics.parquet` (séries por `experiment_id`, `scenario_id`, `seed`, `month` e decomposição direto/indireto/induzido) e `snapshots.parquet` (estados por setor e porte).

---

## Estrutura do Repositório

```text
abm-sfc-macro/
├── .claude/agents/          # Subagentes especializados para desenvolvimento e auditoria
├── configs/                 # Configurações declarativas de base e grades de cenários
├── data/                    # Artefatos gerados (t0/ e results/<experiment_id>/)
├── docs/                    # ADRs, contracts.md, regras SFC e fontes de diagramas
├── libs/                    # Contratos Pydantic/Arrow, SFC Ledger e utilitários de I/O/seeds
├── paper/                   # Manuscrito em LaTeX, figuras, tabelas e metadados de reprodutibilidade
├── sdks/                    # Cliente Python programático para simulação, OLAP e auditoria
├── services/                # scenario-generator, economic-engine, economic-scenario,
│                            # economic-explorer, einn-surrogate e llm-analyst
├── tests/                   # Testes unitários, de propriedade/estresse SFC e ponta a ponta
└── pyproject.toml / Makefile

```

---

## Início Rápido

```bash
pip install -e ".[dev]"
pytest
make simulate
make api

```

---

## Governança, Rigor Metodológico e Referências Internas

* **Especificação de Requisitos e Arquitetura:** `docs/architecture/` e `docs/architecture/contracts.md`
* **Regras de Consistência Estoque-Fluxo (SFC):** `docs/architecture/sfc-accounting-rules.md`
* **Manuscrito Acadêmico e Reprodutibilidade:** `paper/`