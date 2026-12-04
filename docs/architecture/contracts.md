# Especificação Normativa de Contratos de Dados e Artefatos (`contracts.md`)

**Versão:** 2.0.0

**Caminho Canônico:** `docs/architecture/contracts.md`

**Implementação Associada:** `libs/contracts/` (`Pydantic v2`, `Apache Arrow` / `Parquet` schemas, enums e validadores)

**Escopo:** Contratos imutáveis de intercâmbio entre `scenario-generator`, `economic-engine`, `economic-scenario`, `economic-explorer`, `einn-surrogate` e `llm-analyst`.

---

## 1. Princípios Normativos dos Contratos

1. **Imutabilidade Após Geração:** Uma vez gravados em `data/t0/<t0_id>/` ou `data/results/<experiment_id>/`, os arquivos de contrato não devem ser editados *in-place*. Alterações de parâmetros, sementes ou versões de schema exigem novo identificador (`t0_id` ou `experiment_id`).
2. **Tipagem Estrita e Ausência de Valores Inválidos:** Todo campo numérico contínuo (`float64`) deve ser finito (`isfinite == True`, sem `NaN` ou `±inf`) onde exigido pelo contrato; campos categóricos devem pertencer a domínios fechados (`Enum`); campos opcionais aplicáveis apenas a determinado tipo de entidade ou estrato devem usar `null` explícito em vez de sentinelas mágicas (como `-1` ou `""`).
3. **Alinhamento Entre Validação em Memória e Persistência Colunar:** Os modelos `Pydantic v2` em `libs/contracts/` devem corresponder biunivocamente aos esquemas `PyArrow`/`Parquet` e `JSON` utilizados na leitura e escrita.
4. **Rastreabilidade de Versão e Hash:** Todo artefato deve ser rastreável a `schema_version`, `generator_version` / `engine_version` e `config_hash` (SHA-256 canônico).

---

## 2. Domínios Categóricos e Convenções Globais

* **Tipos de Agente (`agent_type`):** `"HOUSEHOLD"` | `"FIRM"`
* **Setores Produtivos (`sector`):** `"INDUSTRIA"` | `"COMERCIO"` | `"SERVICOS"`
* **Porte de Firma (`firm_size`):** `"PME"` | `"GRANDE"`
* **Condição Ocupacional (`employment_status`):** `"FORMAL"` | `"INFORMAL"` | `"UNEMPLOYED"`
* **Estratos de Snapshot (`stratum_type`):** `"SECTOR"` | `"FIRM_SIZE"` | `"COMBINED_SECTOR_SIZE"` | `"INCOME_QUINTILE"` | `"EMPLOYMENT_STATUS"`
* **Status de Experimento (`status`):** `"RUNNING"` | `"COMPLETED"` | `"FAILED"` | `"PARTIAL"`
* **Tolerância Contábil SFC:** Resíduo absoluto de fechamento de soma zero estritamente menor que $10^{-10}$ em cada passo mensal.

---

## 3. Artefatos do Estado Inicial Determinístico ($t_0$)

Localização padrão: `data/t0/<t0_id>/`. Gerados atomicamente pelo `scenario-generator` a partir de `seed_t0`.

### 3.1 `config.json` (Configuração Validada e Hash Canônico)

Registra a configuração completa validada por `Pydantic v2`, a semente inicial e os metadados de reprodutibilidade.

| Campo | Tipo JSON | Obrigatório | Descrição e Regra de Validação |
| --- | --- | --- | --- |
| `schema_version` | `string` | Sim | Versão semântica do contrato (ex.: `"2.0.0"`). |
| `t0_id` | `string` | Sim | Identificador único do conjunto de estado inicial em $t_0$. |
| `generator_version` | `string` | Sim | Versão do `scenario-generator` e referência de revisão/commit. |
| `created_at_utc` | `string` (ISO-8601) | Sim | Carimbo de data/hora UTC da geração. |
| `seed_t0` | `integer` | Sim | Inteiro não negativo (`>= 0`) usado como raiz determinística em $t_0$. |
| `config_hash` | `string` | Sim | Digest SHA-256 (64 hex chars) da serialização JSON canônica dos parâmetros. |
| `n_households` | `integer` | Sim | Número de famílias $N_H$ (`>= 1`). |
| `n_firms` | `integer` | Sim | Número de firmas $N_F$ (`>= 1`). |
| `population` | `object` | Sim | Parâmetros de mistura Log-Normal + Pareto para renda, $\text{MPC}_h \in (0, 1]$, saldos iniciais, proporções de `PME`/`GRANDE` e participação setorial (`INDUSTRIA`, `COMERCIO`, `SERVICOS`). |
| `labor_market` | `object` | Sim | Proporções/regras iniciais de `FORMAL`, `INFORMAL` e `UNEMPLOYED`, salário mínimo, pisos e parâmetros de ajuste salarial. |
| `input_output` | `object` | Sim | Coeficientes técnicos intersetoriais ($a_{ij}$) e regras de demanda intermediária entre `INDUSTRIA`, `COMERCIO` e `SERVICOS`. |
| `fiscal_financial` | `object` | Sim | Alíquotas de tributos (renda, consumo, folha/produção), regras de transferências, gastos públicos, taxa básica de juros e regras de crédito/liquidez. |

### 3.2 `agents_t0.parquet` (Tabela Unificada de Agentes em $t_0$)

Visão consolidada de todas as entidades iniciais ($N_H + N_F$ registros) para inspeção unificada, carregamento rápido ou consultas OLAP iniciais.

| Coluna | Tipo Arrow / Parquet | Nullable | Descrição e Regra |
| --- | --- | --- | --- |
| `t0_id` | `string` | Não | Identificador do estado inicial $t_0$. |
| `seed_t0` | `int64` | Não | Semente utilizada na geração de $t_0$. |
| `agent_id` | `string` | Não | Identificador único do agente em todo o universo $t_0$ (`unique == True`). |
| `agent_type` | `string` | Não | `"HOUSEHOLD"` ou `"FIRM"`. |
| `sector` | `string` | Sim | `"INDUSTRIA"`, `"COMERCIO"` ou `"SERVICOS"` (preenchido para `"FIRM"`; `null` para `"HOUSEHOLD"`). |
| `firm_size` | `string` | Sim | `"PME"` ou `"GRANDE"` (preenchido para `"FIRM"`; `null` para `"HOUSEHOLD"`). |
| `employment_status` | `string` | Sim | `"FORMAL"`, `"INFORMAL"` ou `"UNEMPLOYED"` (preenchido para `"HOUSEHOLD"`; `null` para `"FIRM"`). |
| `income_or_revenue_t0` | `float64` | Não | Renda inicial (família) ou receita/escala inicial (firma), `>= 0.0`, finito. |
| `cash_balance_t0` | `float64` | Não | Saldo inicial de caixa/depósitos líquidos, finito. |
| `debt_balance_t0` | `float64` | Não | Estoque inicial de dívida/passivo financeiro, `>= 0.0`, finito. |
| `inventory_t0` | `float64` | Não | Estoque físico inicial (`>= 0.0` para firmas; `0.0` para famílias), finito. |
| `wage_or_cost_t0` | `float64` | Não | Salário/rendimento unitário (família) ou custo unitário/folha base (firma), `>= 0.0`, finito. |
| `mpc` | `float64` | Sim | Propensão marginal a consumir $\text{MPC}_h \in (0.0, 1.0]$ para famílias; `null` para firmas. |

### 3.3 `households_t0.parquet` (Tabela Especializada de Famílias em $t_0$)

Contém os $N_H$ registros de famílias com atributos específicos de distribuição assimétrica e comportamento de consumo/trabalho.

| Coluna | Tipo Arrow / Parquet | Nullable | Descrição e Regra |
| --- | --- | --- | --- |
| `t0_id` | `string` | Não | Identificador do estado inicial $t_0$. |
| `household_id` | `string` | Não | Identificador único da família (`unique == True`). |
| `income_t0` | `float64` | Não | Renda inicial gerada pela distribuição mista Log-Normal + Pareto (`>= 0.0`, finito). |
| `income_regime` | `string` | Não | Estrato/regime de geração (`"LOGNORMAL_CORE"` ou `"PARETO_TAIL"`). |
| `mpc` | `float64` | Não | Propensão marginal a consumir $\text{MPC}_h \in (0.0, 1.0]$, finito. |
| `cash_t0` | `float64` | Não | Depósitos/liquidez inicial da família (`>= 0.0`, finito). |
| `debt_t0` | `float64` | Não | Endividamento inicial da família (`>= 0.0`, finito). |
| `employment_status` | `string` | Não | `"FORMAL"`, `"INFORMAL"` ou `"UNEMPLOYED"`. |
| `assigned_firm_id` | `string` | Sim | `firm_id` empregador quando empregada; `null` quando desempregada ou sem vínculo alocado. |
| `wage_t0` | `float64` | Não | Salário ou rendimento do trabalho inicial (`>= 0.0`, finito). |

### 3.4 `firms_t0.parquet` (Tabela Especializada de Firmas em $t_0$)

Contém os $N_F$ registros de firmas com segmentação por porte e setor, estrutura produtiva e condições financeiras iniciais.

| Coluna | Tipo Arrow / Parquet | Nullable | Descrição e Regra |
| --- | --- | --- | --- |
| `t0_id` | `string` | Não | Identificador do estado inicial $t_0$. |
| `firm_id` | `string` | Não | Identificador único da firma (`unique == True`). |
| `sector` | `string` | Não | `"INDUSTRIA"`, `"COMERCIO"` ou `"SERVICOS"`. |
| `firm_size` | `string` | Não | `"PME"` ou `"GRANDE"`. |
| `revenue_t0` | `float64` | Não | Faturamento/receita base inicial (`>= 0.0`, finito). |
| `cash_t0` | `float64` | Não | Caixa inicial disponível (`>= 0.0`, finito). |
| `debt_t0` | `float64` | Não | Passivo/crédito inicial (`>= 0.0`, finito). |
| `inventory_t0` | `float64` | Não | Estoque físico inicial (`>= 0.0`, finito). |
| `unit_cost_t0` | `float64` | Não | Custo unitário inicial (`>= 0.0`, finito). |
| `markup_t0` | `float64` | Não | Margem de *mark-up* inicial sobre custos (`>= 0.0`, finito). |
| `io_coeff_industria` | `float64` | Não | Coeficiente técnico de insumo proveniente de `INDUSTRIA` (`>= 0.0`, finito). |
| `io_coeff_comercio` | `float64` | Não | Coeficiente técnico de insumo proveniente de `COMERCIO` (`>= 0.0`, finito). |
| `io_coeff_servicos` | `float64` | Não | Coeficiente técnico de insumo proveniente de `SERVICOS` (`>= 0.0`, finito). |

---

## 4. Artefatos de Execução e Resultados de Monte Carlo

Localização padrão: `data/results/<experiment_id>/`. Gerados pelo `economic-scenario` sobre o `economic-engine` com persistência incremental em *streaming*.

### 4.1 `metadata.json` (Metadados, Mapa de Sementes e Auditoria SFC)

Garante a reprodutibilidade integral do experimento e resume a integridade contábil de todas as trajetórias.

| Campo | Tipo JSON | Obrigatório | Descrição e Regra |
| --- | --- | --- | --- |
| `schema_version` | `string` | Sim | Versão do contrato de metadados. |
| `experiment_id` | `string` | Sim | Identificador único do experimento. |
| `t0_id` | `string` | Sim | Referência ao conjunto inicial em `data/t0/<t0_id>/`. |
| `config_hash` | `string` | Sim | Hash SHA-256 canônico da configuração do experimento. |
| `seed_t0` | `integer` | Sim | Semente do estado inicial $t_0$. |
| `master_seed` | `integer` | Sim | Semente mestra usada na derivação estocástica de Monte Carlo. |
| `seed_derivation_method` | `string` | Sim | Algoritmo de derivação (ex.: `"numpy.random.SeedSequence"`). |
| `seed_map` | `object` / `array` | Sim | Mapeamento explícito e completo de cada `(scenario_id, replica_idx)` para sua `seed` (`int64`) e parâmetros aplicados do cenário $\theta_k$. |
| `scenarios` | `array<object>` | Sim | Definição da grade de cenários $\Theta = \{\theta_1, \dots, \theta_K\}$, incluindo identificação da linha de base $\theta_0$ e choques/parâmetros de cada cenário. |
| `horizon_months` | `integer` | Sim | Número de passos mensais $T$ simulados ($t_1 \to t_N$, `>= 1`). |
| `replicates_per_scenario` | `integer` | Sim | Quantidade $M$ de réplicas de Monte Carlo por cenário (`>= 1`). |
| `sfc_max_abs_imbalance` | `float64` | Sim | Maior valor absoluto do resíduo contábil SFC $\max_{t, k, m} \left |
| `sfc_violations_count` | `integer` | Sim | Quantidade de passos/réplicas que excederam a tolerância SFC (`0` em execuções válidas). |
| `status` | `string` | Sim | `"RUNNING"`, `"COMPLETED"`, `"FAILED"` ou `"PARTIAL"`. |
| `started_at_utc` / `finished_at_utc` | `string` | Sim / Condicional | Carimbos UTC de início e término. |
| `software_versions` | `object` | Sim | Versões dos módulos (`scenario_generator`, `economic_engine`, `economic_scenario`, `contracts`, `sfc_core`). |

### 4.2 `metrics.parquet` (Séries Mensais e Decomposição de Impacto)

Tabela colunar particionada/consultável por trajetória e mês, armazenando agregados macroeconômicos, de trabalho, fiscais, contábeis e a decomposição de impacto.

| Coluna | Tipo Arrow / Parquet | Nullable | Descrição e Regra |
| --- | --- | --- | --- |
| `experiment_id` | `string` | Não | Identificador do experimento. |
| `scenario_id` | `string` | Não | Identificador do cenário $\theta_k \in \Theta$. |
| `seed` | `int64` | Não | Semente específica da réplica $s_{k,m}$. |
| `replica_idx` | `int32` | Não | Índice da réplica $m \in \{1, \dots, M\}$. |
| `month` | `int32` | Não | Índice do passo mensal $t \in \{1, \dots, N\}$. |
| `gdp` | `float64` | Não | Produto agregado mensal, finito. |
| `inflation_rate` | `float64` | Não | Taxa de inflação mensal (variação percentual do nível de preços), finito. |
| `price_level` | `float64` | Não | Índice geral de preços no mês $t$ (`> 0.0`, finito). |
| `unemployment_rate` | `float64` | Não | Taxa de desemprego das famílias no intervalo `[0.0, 1.0]`, finito. |
| `informality_rate` | `float64` | Não | Proporção de ocupados em condição `INFORMAL` no intervalo `[0.0, 1.0]`, finito. |
| `wage_bill` | `float64` | Não | Massa salarial total liquidada no mês, `>= 0.0`, finito. |
| `consumption_total` | `float64` | Não | Consumo agregado das famílias no mês, `>= 0.0`, finito. |
| `government_spending` | `float64` | Não | Gastos/compras públicas e transferências no mês, finito. |
| `tax_revenue` | `float64` | Não | Arrecadação tributária total no mês, finito. |
| `fiscal_balance` | `float64` | Não | Saldo fiscal mensal do governo, finito. |
| `credit_outstanding` | `float64` | Não | Estoque total de crédito/financiamento ao final do mês, `>= 0.0`, finito. |
| `interest_rate` | `float64` | Não | Taxa de juros vigente no período, finito. |
| `impact_total` | `float64` | Sim | Variação total $\Delta \mathbf{y}_{\text{total}}$ em relação à linha de base $\theta_0$ (quando aplicável/calculada). |
| `impact_direct` | `float64` | Sim | Parcela direta $\Delta \mathbf{y}_{\text{direto}}$ da decomposição de impacto. |
| `impact_indirect` | `float64` | Sim | Parcela indireta $\Delta \mathbf{y}_{\text{indireto}}$ via cadeia insumo-produto. |
| `impact_induced` | `float64` | Sim | Parcela induzida $\Delta \mathbf{y}_{\text{induzido}}$ via renda/emprego e consumo ($\text{MPC}_h$). |
| `sfc_residual` | `float64` | Não | Resíduo líquido da matriz de fluxos SFC no mês $t$; `abs(sfc_residual) < 1e-10`. |
| `sfc_is_valid` | `bool` | Não | `True` se o fechamento contábil SFC do passo atendeu à tolerância; `False` caso contrário. |

### 4.3 `snapshots.parquet` (Estados Desagregados por Setor, Porte e Estratos)

Tabela colunar para análise estrutural da heterogeneidade entre setores (`INDUSTRIA`, `COMERCIO`, `SERVICOS`), porte de firmas (`PME`, `GRANDE`) e demais estratos relevantes.

| Coluna | Tipo Arrow / Parquet | Nullable | Descrição e Regra |
| --- | --- | --- | --- |
| `experiment_id` | `string` | Não | Identificador do experimento. |
| `scenario_id` | `string` | Não | Identificador do cenário $\theta_k$. |
| `seed` | `int64` | Não | Semente da réplica $s_{k,m}$. |
| `replica_idx` | `int32` | Não | Índice da réplica $m$. |
| `month` | `int32` | Não | Mês do *snapshot* ($t \in \{1, \dots, N\}$). |
| `stratum_type` | `string` | Não | Tipo de estratificação (`"SECTOR"`, `"FIRM_SIZE"`, `"COMBINED_SECTOR_SIZE"`, `"INCOME_QUINTILE"`, `"EMPLOYMENT_STATUS"`). |
| `stratum_key` | `string` | Não | Chave do estrato (ex.: `"INDUSTRIA"`, `"COMERCIO"`, `"SERVICOS"`, `"PME"`, `"GRANDE"`, `"INDUSTRIA|PME"`, `"GRANDE|SERVICOS"`, etc.). |
| `sector` | `string` | Sim | Setor (`"INDUSTRIA"`, `"COMERCIO"`, `"SERVICOS"`) quando aplicável ao estrato; caso contrário `null`. |
| `firm_size` | `string` | Sim | Porte (`"PME"` ou `"GRANDE"`) quando aplicável ao estrato; caso contrário `null`. |
| `agent_count` | `int64` | Não | Quantidade de agentes/unidades no estrato no instante `month` (`>= 0`). |
| `output_or_income` | `float64` | Não | Valor agregado/produção (firmas/setor/porte) ou renda total (famílias/estrato), finito. |
| `cash_total` | `float64` | Não | Soma de saldos de caixa/depósitos do estrato, finito. |
| `debt_total` | `float64` | Não | Soma de dívidas/passivos financeiros do estrato (`>= 0.0`), finito. |
| `inventory_total` | `float64` | Não | Soma de estoques físicos do estrato (`>= 0.0`), finito. |
| `employment_count` | `int64` | Sim | Número de postos de trabalho ou ocupados no estrato (`>= 0`), quando aplicável. |
| `informal_share` | `float64` | Sim | Proporção de informalidade no estrato em `[0.0, 1.0]`, quando aplicável. |
| `impact_direct` | `float64` | Sim | Contribuição direta $\Delta \mathbf{y}_{\text{direto}}$ no estrato/mês, quando aplicável. |
| `impact_indirect` | `float64` | Sim | Contribuição indireta $\Delta \mathbf{y}_{\text{indireto}}$ no estrato/mês, quando aplicável. |
| `impact_induced` | `float64` | Sim | Contribuição induzida $\Delta \mathbf{y}_{\text{induzido}}$ no estrato/mês, quando aplicável. |

---

## 5. Regras de Validação, Compatibilidade e Evolução de Schema

1. **Validação em Tempo de Escrita e Leitura:** Todo produtor (`scenario-generator` e `economic-scenario`) deve validar tipos e domínios antes de finalizar arquivos, e todo consumidor (`economic-engine`, `economic-explorer`, `einn-surrogate`, `llm-analyst`, `sdks/python-client`) deve verificar colunas obrigatórias e versões de schema ao abrir um diretório de artefatos.
2. **Evolução Compatível de Colunas:** Novas colunas opcionais (`nullable=True`) podem ser adicionadas em versões menores/compatíveis sem quebrar leitores baseados em projeção explícita de colunas; renomeações, alterações de tipo incompatíveis ou remoção de colunas obrigatórias exigem incremento de versão de schema e atualização conjunta em `libs/contracts/` e `docs/architecture/contracts.md`.
3. **Integridade do `sfc_max_abs_imbalance`:** Um experimento só é considerado contabilmente íntegro quando `sfc_violations_count == 0` e `sfc_max_abs_imbalance < 1e-10`. Qualquer violação deve ser explicitamente sinalizada em `metadata.json` e nos endpoints de auditoria do `economic-explorer`.