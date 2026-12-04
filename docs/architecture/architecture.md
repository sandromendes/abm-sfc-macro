# Especificação Completa de Arquitetura e Requisitos (SAD/SRS) — Ecossistema Híbrido ABM + SFC com Camadas EINN e LLM Local

**Versão:** 2.0.0 (Edição de Densidade Arquitetural e Rigor Metodológico)

**Domínio:** Simulação Macroeconômica Baseada em Agentes Heterogêneos (ABM), Contabilidade Estoque-Fluxo Consistente (SFC), Orquestração de Monte Carlo, Consulta OLAP Colunar, Redes Neurais *Economic-Informed* (EINNs) e Agentes Cognitivos Locais

---

## 1. Visão Arquitetural, Fundamentos Matemáticos e Invariantes do Sistema

### 1.1 Propósito e Posicionamento Científico

Este documento especifica a arquitetura de software, os contratos de dados, as formulações contábeis e matemáticas, os mecanismos de execução concorrente e os critérios de verificação de um sistema híbrido de modelagem macroeconômica. O projeto integra **modelagem baseada em agentes heterogêneos** ABM, **contabilidade estoque-fluxo consistente** SFC, **matrizes insumo-produto** IO, **simulação de Monte Carlo**, **consultas analíticas multidimensionais** OLAP, **redes neurais informadas pela economia** EINNs e **agentes baseados em modelos de linguagem locais** LLM.

A arquitetura é projetada para eliminar três falhas recorrentes em simulações econômicas computacionais:

1. **Acoplamento indevido entre síntese inicial, motor mensal e análise:** Misturar geração de população, simulação passo-a-passo e agregação analítica impede reuso determinístico do estado inicial em experimentos contrafactuais e dificulta o isolamento de falhas.
2. **Gargalos de I/O e exaustão de memória:** Gravar arquivos em disco a cada passo mensal ou carregar milhões de registros de trajetórias de Monte Carlo em memória principal degrada o desempenho e limita a escala amostral.
3. **Inconsistência contábil sob desequilíbrio:** Muitos modelos baseados em agentes não impõem fechamento estrito de soma zero quando ocorrem fricções reais (desemprego, racionamento de crédito, estoques invendidos ou choques de insumos), gerando criação ou destruição espúria de recursos financeiros.

### 1.2 Arquitetura em Estágios e Fronteiras de Dependência

O sistema adota um *pipeline* em estágios com contratos imutáveis em disco e execução isolada por fronteira de responsabilidade:

* **`scenario-generator` (Síntese em $t_0$):** Valida parâmetros com `Pydantic v2`, deriva fluxos aleatórios determinísticos a partir de `seed_t0` e gera `agents_t0.parquet` e `config.json`.
* **`economic-engine` (Motor em Memória RAM, $t_1 \to t_N$):** Carrega o estado inicial em memória principal, executa o ciclo mensal dos agentes, mercados e matriz insumo-produto, aplica a decomposição de impacto e audita o fechamento contábil no `SFC_Ledger` sem realizar I/O em disco durante o laço temporal.
* **`economic-scenario` (Orquestração e Persistência em Streaming):** Gera grades paramétricas $\Theta = \{\theta_1, \dots, \theta_K\}$ e réplicas de Monte Carlo ($M$ sementes por cenário via `SeedSequence`), despacha execuções paralelas isoladas e grava incrementalmente `metadata.json`, `metrics.parquet` e `snapshots.parquet` em `data/results/<experiment_id>/`.
* **`economic-explorer` (OLAP, API REST e Interface Web):** Executa consultas SQL vetorizadas diretamente sobre os arquivos Parquet via **DuckDB**, expõe endpoints tipados em **FastAPI** e renderiza visualizações analíticas em **React** + **TypeScript** + **Tailwind CSS**.
* **`einn-surrogate` e `llm-analyst` (Camadas de IA Local):** Treinam e inferem redes neurais em **PyTorch** com penalização contábil e intersetorial na função de perda, e operam agentes LLM locais via **Ollama** em modo *offline-first* para tradução estruturada de políticas e síntese qualitativa.

#### Regras de Dependência Entre Pacotes

* `libs/contracts` e `libs/sfc-core` não dependem de nenhum serviço (`services/*`) nem de frameworks web, bancos analíticos, `torch` ou `ollama`.
* `services/scenario-generator` depende apenas de `libs/contracts`, `libs/io-utils`, `pydantic`, `numpy`, `polars`/`pyarrow` e biblioteca padrão.
* `services/economic-engine` depende apenas de `libs/contracts`, `libs/sfc-core`, `numpy`, `polars`/`pyarrow` (na carga inicial) e biblioteca padrão. É proibida qualquer importação de `duckdb`, `fastapi`, `torch`, `httpx`/`ollama` ou escrita em disco dentro de `SimulationRunner.step()`.
* `services/economic-scenario` consome `libs/contracts`, `libs/sfc-core`, `libs/io-utils`, `economic-engine` e bibliotecas de paralelismo/serialização.
* `services/economic-explorer` consome `libs/contracts`, `duckdb`, `fastapi` e `pydantic` no *backend*, e `react`/`typescript`/`tailwindcss` no *frontend*. Não deve carregar bases Parquet inteiras em memória via leitura irrestrita para RAM.
* `services/einn-surrogate` e `services/llm-analyst` leem artefatos/sumários via contratos e `duckdb`/`pyarrow` e operam localmente com `torch` e `ollama`.

---

## 2. Formalização Contábil (SFC), Microfundamentos e Decomposição de Impacto

### 2.1 Matriz de Fluxos e Identidades Estoque-Fluxo Consistentes (SFC)

Em cada instante discreto $t \in \{1, \dots, N\}$, o sistema modela os fluxos monetários e financeiros entre os setores institucionais: famílias ($H$), firmas ($F$), governo ($G$), sistema financeiro ($B$) e setor externo ($X$, quando habilitado).

Para cada setor $s \in \mathcal{S}$, o fluxo líquido de fundos $\Phi_{s,t}$ deve satisfazer a identidade de soma zero em todo passo mensal:

$$\sum_{s \in \mathcal{S}} \Phi_{s,t} = 0, \qquad \forall t \in \{1, \dots, N\}$$

Na implementação numérica do `SFC_Ledger`, o resíduo contábil $\varepsilon_t^{\text{SFC}}$ deve atender ao invariante estrito:

$$\varepsilon_t^{\text{SFC}} = \left| \sum_{s \in \mathcal{S}} \Phi_{s,t} \right| < 10^{-10}$$

#### Consistência Estoque-Fluxo (SFC)

Para cada ativo ou passivo financeiro ou real indexado por $a \in \mathcal{A}$ e setor/agente $i$, a evolução de estoque entre $t-1$ e $t$ obedece à relação:

$$\mathbf{E}_{i,a,t} = \mathbf{E}_{i,a,t-1} + \mathbf{F}_{i,a,t} + \mathbf{V}_{i,a,t}$$

onde $\mathbf{F}_{i,a,t}$ representa o fluxo líquido transacionado no período $t$ e $\mathbf{V}_{i,a,t}$ representa reavaliações explícitas (quando permitidas pelo regime contábil), sem termos residuais implícitos.

#### Preservação Contábil sob Desequilíbrio Temporário

Quando ocorre desequilíbrio entre oferta e demanda em um mercado (ex.: excesso de produção não absorvido no período, escassez de insumo intermediário, desemprego involuntário ou racionamento de crédito), o motor não força artificialmente o equilíbrio via criação ou destruição contábil de moeda. Em vez disso:

1. O excesso ou déficit físico ajusta estoques reais ($\mathbf{I}_{f,t}$), utilização de capacidade, emprego/horas ou preços/margens segundo regras explícitas do agente e do mercado.
2. Todo pagamento efetivamente liquidado (salários, compras intermediárias, consumo final, tributos, transferências, juros e amortizações/empréstimos) é registrado simultaneamente na origem e no destino dentro da matriz de transações do período $t$.
3. Se o resíduo de fechamento ultrapassar $10^{-10}$, o `SFC_Ledger` emite falha diagnóstica contendo `month`, `seed`, `scenario_id`, balanço por setor e vetor de discrepância.

### 2.2 Microfundamentos dos Agentes Heterogêneos

#### Famílias ($h \in \{1, \dots, N_H\}$)

Cada família possui estado inicial em $t_0$ e evolução mensal em $t_1 \to t_N$:

* **Renda e Distribuição Assimétrica:** Renda base inicial calibrada por composição de núcleo **Log-Normal** (salários e rendimentos típicos) e cauda superior de **Pareto** (concentração na faixa superior de renda), evitando colapso da assimetria distributiva.
* **Propensão Marginal a Consumir ($\text{MPC}_h$):** Coeficiente $\text{MPC}_h \in (0, 1]$, calibrado de forma coerente com restrição de liquidez e nível de renda/riqueza líquida, governando a fração da renda disponível e buffer de liquidez alocada ao consumo em bens e serviços.
* **Condição Ocupacional:** Estado discreto em $\{ \text{FORMAL}, \text{INFORMAL}, \text{DESEMPREGADO} \}$, sujeito a transições induzidas pela dinâmica do mercado de trabalho, salário mínimo, custos trabalhistas e choques de demanda.
* **Ativos Líquidos:** Saldo de depósitos/caixa que absorve poupança líquida ou atenua choques de renda dentro dos limites de liquidez da família.

#### Firmas ($f \in \{1, \dots, N_F\}$)

Cada firma é caracterizada por:

* **Porte e Setor:** Porte em $\{ \text{PME}, \text{GRANDE} \}$ e setor produtivo em $\{ \text{INDUSTRIA}, \text{COMERCIO}, \text{SERVICOS} \}$.
* **Produção, Precificação e Insumo-Produto:** Planejamento de produção com base em expectativas de demanda e estoques desejados, precificação baseada em custo unitário mais *mark-up* setorial/de mercado, e demanda de insumos intermediários regida por coeficientes técnicos da matriz insumo-produto ($a_{ij}$).
* **Trabalho, Caixa e Crédito:** Demanda por mão de obra (formal e informal), gestão de caixa operacional, pagamento de tributos e folha, e acesso a crédito bancário — com assimetria de prêmios de risco, garantias ou racionamento entre `PME` e `GRANDE` em fases de aperto financeiro.

#### Governo e Sistema Financeiro

* **Governo:** Arrecada tributos (sobre renda, consumo e folha/produção), executa despesas correntes/compras públicas e paga transferências ou pisos salariais/benefícios conforme parâmetros fiscais do cenário.
* **Sistema Financeiro:** Intermedia depósitos e crédito, aplica taxa básica de juros e regras de alocação de empréstimos, mantendo coerência entre ativos/passivos financeiros e fluxos de juros.

### 2.3 Decomposição Estrutural de Impacto

Para comparar um cenário contrafactual $\theta_k$ contra um cenário de linha de base $\theta_0$ sobre um vetor ou série de interesse $\mathbf{y}$, a variação total é decomposta em três parcelas aditivas:

$$\Delta \mathbf{y}_{\text{total}} = \mathbf{y}(\theta_k) - \mathbf{y}(\theta_0) = \Delta \mathbf{y}_{\text{direto}} + \Delta \mathbf{y}_{\text{indireto}} + \Delta \mathbf{y}_{\text{induzido}}$$

* **Efeito Direto ($\Delta \mathbf{y}_{\text{direto}}$):** Impacto imediato no setor, agente ou variável diretamente atingido pelo choque inicial (ex.: alteração de alíquota, piso salarial, transferência direta ou choque de produtividade/custo inicial).
* **Efeito Indireto ($\Delta \mathbf{y}_{\text{indireto}}$):** Propagação intersetorial ao longo da cadeia produtiva via matriz insumo-produto entre `INDUSTRIA`, `COMERCIO` e `SERVICOS` (compras e vendas intermediárias, gargalos de insumos e ajustes de preços/estoques).
* **Efeito Induzido ($\Delta \mathbf{y}_{\text{induzido}}$):** Efeito de segunda ordem gerado pela variação de emprego, massa salarial, formalidade/informalidade e renda disponível das famílias, convertida em novo consumo por meio de $\text{MPC}_h$ e realimentada na economia.

---

## 3. Especificação Técnica dos Artefatos, Esquemas e Contratos

### 3.1 `config.json` (Contrato de Configuração Validada)

Gerado em `data/t0/<scenario_or_t0_id>/config.json` e referenciado em cada experimento:

| Campo | Tipo | Descrição e Regra |
| --- | --- | --- |
| `schema_version` | `string` | Versão semântica do contrato de configuração (ex.: `"1.0.0"`). |
| `generator_version` | `string` | Versão do `scenario-generator` e identificador de revisão do código. |
| `seed_t0` | `integer` (`>= 0`) | Semente explícita usada na síntese determinística do estado inicial em $t_0$. |
| `config_hash` | `string` (SHA-256) | Hash canônico calculado sobre a representação normalizada dos parâmetros. |
| `population` | `object` | Quantidades $N_H$, $N_F$, proporções setoriais, participação de `PME`/`GRANDE` e parâmetros de distribuição de renda/Pareto. |
| `labor_and_consumption` | `object` | Parâmetros de $\text{MPC}_h$, taxas/regras de formalidade, informalidade, desemprego e salário mínimo. |
| `input_output` | `object` | Matriz ou coeficientes técnicos de insumo-produto entre `INDUSTRIA`, `COMERCIO` e `SERVICOS`. |
| `fiscal_and_financial` | `object` | Alíquotas tributárias, regras de transferência, gastos públicos, taxa de juros e parâmetros de crédito. |

### 3.2 `agents_t0.parquet` (Estado Inicial Tipado em $t_0$)

Armazenado em formato colunar comprimido (`Apache Parquet`) em `data/t0/<id>/agents_t0.parquet`:

* **Colunas de Identificação e Classificação:** `agent_id` (identificador único), `agent_type` (`"HOUSEHOLD"` | `"FIRM"`), `sector` (`"INDUSTRIA"` | `"COMERCIO"` | `"SERVICOS"` | `null` para famílias), `firm_size` (`"PME"` | `"GRANDE"` | `null` para famílias), `employment_status` (`"FORMAL"` | `"INFORMAL"` | `"UNEMPLOYED"` | `null` para firmas).
* **Colunas Econômicas e Comportamentais:** `income_or_revenue_t0` (`float64`), `cash_balance_t0` (`float64`), `debt_balance_t0` (`float64`), `inventory_t0` (`float64`), `wage_or_cost_t0` (`float64`), `mpc` (`float64`, preenchido para famílias).
* **Invariantes de Schema:** Ausência de valores `NaN`/`±inf`, unicidade de `agent_id`, domínios categóricos válidos e coerência de tipos entre `PyArrow`/`Polars` e `libs/contracts`.

### 3.3 `metadata.json` (Rastreabilidade do Experimento de Monte Carlo)

Armazenado em `data/results/<experiment_id>/metadata.json`:

* Identificadores: `experiment_id`, `t0_id`, `created_at_utc`, `status` (`"RUNNING"` | `"COMPLETED"` | `"FAILED"` | `"PARTIAL"`).
* Reprodutibilidade: `seed_t0`, `master_seed`, estratégia de derivação (`SeedSequence`), mapeamento explícito de `(scenario_id, replica_idx) -> seed_value` e `config_hash`.
* Escopo experimental: horizonte temporal $T$ ($t_1 \to t_N$), número de réplicas $M$ por cenário, lista de cenários $\Theta = \{\theta_1, \dots, \theta_K\}$ e frequências de *snapshot*.
* Resumo de auditoria: `max_sfc_residual` observado em todas as trajetórias, contagem de violações SFC (deve ser `0` para experimento válido) e versão de código/schema.

### 3.4 `metrics.parquet` (Séries Temporais Agregadas de Monte Carlo)

Armazenado em `data/results/<experiment_id>/metrics.parquet` via escrita incremental em *streaming*:

* **Chaves de Partição/Consulta:** `experiment_id` (`string`), `scenario_id` (`string`), `seed` (`int64`), `replica_idx` (`int32`), `month` (`int32`, $1 \dots N$).
* **Indicadores Macroeconômicos e do Mercado de Trabalho:** `gdp` (`float64`), `inflation_rate` (`float64`), `price_level` (`float64`), `unemployment_rate` (`float64`), `informality_rate` (`float64`), `wage_bill` (`float64`), `total_consumption` (`float64`), `total_investment` (`float64`).
* **Indicadores Fiscais, Financeiros e Contábeis:** `fiscal_balance` (`float64`), `tax_revenue` (`float64`), `transfers_paid` (`float64`), `credit_volume` (`float64`), `interest_rate` (`float64`), `sfc_residual` (`float64`), `sfc_is_valid` (`bool`).

### 3.5 `snapshots.parquet` (Estados Desagregados Periódicos)

Armazenado em `data/results/<experiment_id>/snapshots.parquet`:

* **Chaves:** `experiment_id`, `scenario_id`, `seed`, `month`, `stratum_type` (`"SECTOR"` | `"FIRM_SIZE"` | `"INCOME_QUINTILE"` | `"EMPLOYMENT_STATUS"`), `stratum_key`.
* **Métricas Desagregadas:** Contagem de agentes ativos, renda/faturamento agregado, caixa agregado, dívida/crédito, estoques, emprego formal/informal e componentes de decomposição de impacto (`impact_direct`, `impact_indirect`, `impact_induced`) quando calculados/registrados.

---

## 4. Requisitos Funcionais Detalhados por Módulo

### 4.1 `scenario-generator`

* **REQ-F-SG-01:** Aceitar configurações via arquivo (`JSON`/`YAML`), invocação programática ou CLI, validando-as integralmente por modelos `Pydantic v2` antes de alocar grandes vetores.
* **REQ-F-SG-02:** Gerar famílias com distribuição assimétrica combinando núcleo Log-Normal e cauda superior Pareto, $\text{MPC}_h \in (0, 1]$, saldos iniciais não negativos e estado ocupacional consistente com parâmetros alvo.
* **REQ-F-SG-03:** Gerar firmas com atributos `PME` ou `GRANDE`, setores `INDUSTRIA`, `COMERCIO` e `SERVICOS`, caixa, estoques, custos/salários e matriz de coeficientes técnicos insumo-produto.
* **REQ-F-SG-04:** Derivar geradores independentes a partir de `np.random.default_rng(seed_t0)` (`Generator.spawn`) e gravar `agents_t0.parquet` e `config.json` de forma atômica (escrita em arquivo temporário e substituição atômica) para evitar artefatos parciais.

### 4.2 `economic-engine`

* **REQ-F-EE-01:** Carregar `agents_t0.parquet` e `config.json` para a memória RAM no início da execução e manter o estado completo do modelo em memória durante os passos $t_1 \to t_N$.
* **REQ-F-EE-02:** Executar em cada mês $t_k$: (a) decisões de produção, preços e compras intermediárias das firmas via insumo-produto; (b) alocação de trabalho, salários e transições formal/informal/desemprego; (c) consumo das famílias, gastos públicos, transação de bens e atualização de estoques e preços; (d) operações fiscais e de crédito/juros; e (e) fechamento contábil no `SFC_Ledger`.
* **REQ-F-EE-03:** Calcular e validar o fechamento de soma zero do `SFC_Ledger` a cada mês, lançando erro explícito caso $|\sum \text{Fluxos}_t| \ge 10^{-10}$.
* **REQ-F-EE-04:** Fornecer suporte estruturado ao cálculo de $\Delta \mathbf{y}_{\text{total}} = \Delta \mathbf{y}_{\text{direto}} + \Delta \mathbf{y}_{\text{indireto}} + \Delta \mathbf{y}_{\text{induzido}}$ e à desagregação por porte (`PME` vs. `GRANDE`), setor e estrato de renda.

### 4.3 `economic-scenario`

* **REQ-F-ES-01:** Expandir grades de parâmetros contrafactuais $\Theta = \{\theta_1, \dots, \theta_K\}$ e gerar $M$ sementes determinísticas por cenário a partir de `master_seed` via `numpy.random.SeedSequence`.
* **REQ-F-ES-02:** Executar réplicas e cenários em paralelo em processos isolados sobre o `economic-engine`, limitando threads numéricas por processo quando necessário para evitar contenção de CPU.
* **REQ-F-ES-03:** Transmitir resultados de forma contínua para `metrics.parquet` e `snapshots.parquet` via `pyarrow.parquet.ParquetWriter` dentro de `data/results/<experiment_id>/`, garantindo fechamento seguro dos *writers* mesmo em exceções.
* **REQ-F-ES-04:** Persistir `metadata.json` com parâmetros, sementes, versão do código, hash de configuração e métricas consolidadas de auditoria SFC.

### 4.4 `economic-explorer`

* **REQ-F-EX-01:** Consultar arquivos Parquet diretamente via **DuckDB** com filtragem (*predicate pushdown*) e projeção de colunas, sem carregar bases inteiras de Monte Carlo na memória RAM.
* **REQ-F-EX-02:** Calcular quantis empíricos ($P_{10}, P_{25}, P_{50}, P_{75}, P_{90}$), médias, desvios-padrão e decomposições de impacto ($\Delta \mathbf{y}_{\text{direto}}, \Delta \mathbf{y}_{\text{indireto}}, \Delta \mathbf{y}_{\text{induzido}}$) via SQL no DuckDB.
* **REQ-F-EX-03:** Expor API REST em **FastAPI** com validação `Pydantic v2` para experimentos, séries agregadas (`/api/v1/analytics`), bandas de Monte Carlo (`/api/v1/monte-carlo`), decomposição de impacto (`/api/v1/impact-analysis`) e auditoria SFC (`/api/v1/sfc-audit`).
* **REQ-F-EX-04:** Disponibilizar interface web em **React** + **TypeScript** + **Tailwind CSS** contendo `MonteCarloChart`, `PolicyImpactPanel` e `SFCBalanceView`.

### 4.5 Camadas de IA (`einn-surrogate` e `llm-analyst`)

* **REQ-F-AI-01 (EINNs em PyTorch):** Treinar redes neurais (MLP, LSTM ou TFT) sobre `metrics.parquet` e `snapshots.parquet` utilizando função de perda composta:
$$\mathcal{L}_{\text{total}} = \mathcal{L}_{\text{dados}}(\hat{\mathbf{y}}, \mathbf{y}) + \lambda_{\text{SFC}} \mathcal{L}_{\text{contábil}}(\hat{\mathbf{y}}) + \lambda_{\text{IO}} \mathcal{L}_{\text{insumo-produto}}(\hat{\mathbf{y}})$$


com registro separado de erro preditivo e resíduos contábeis/intersetoriais em treino, validação e teste.
* **REQ-F-AI-02 (Agentes LLM Locais via Ollama):** Executar modelos locais via **Ollama** (ex.: `qwen3:30b-a3b`) em ambiente *offline-first* com validação de saída por `Pydantic v2` para:
1. Traduzir especificações qualitativas de políticas ou choques em estruturas de parâmetros que serão obrigatoriamente validadas pelo `scenario-generator`.
2. Gerar sínteses narrativas fundamentadas exclusivamente nos resultados numéricos, quantis ($P_{10}, P_{50}, P_{90}$), decomposições de impacto e relatórios de auditoria SFC recuperados do sistema.



---

## 5. Requisitos Não Funcionais, Desempenho, Segurança e Confiabilidade

| Código | Categoria | Especificação e Critério Mensurável |
| --- | --- | --- |
| **REQ-NF-01** | Desempenho / I/O | Zero chamadas de I/O em disco dentro do laço mensal $t_1 \to t_N$ do `economic-engine`. |
| **REQ-NF-02** | Memória / Escalabilidade | Uso de memória controlado via *streaming* Parquet (`ParquetWriter`) no `economic-scenario` e leitura filtrada por colunas/predicados no `DuckDB`. |
| **REQ-NF-03** | Concorrência | Isolamento de processos e controle de threads numéricas (`OMP_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `MKL_NUM_THREADS`) em execuções paralelas. |
| **REQ-NF-04** | Reprodutibilidade | Identidade numérica bit-a-bit ao reexecutar um experimento com mesmos `seed_t0`, `master_seed`, grade $\Theta$, configuração e versão de código. |
| **REQ-NF-05** | Aleatoriedade | Proibição de `random` global ou `np.random.seed()`; uso estrito de `numpy.random.Generator` e `numpy.random.SeedSequence`. |
| **REQ-NF-06** | Integridade Numérica | Ausência de `NaN` ou `±inf` não tratados em estados, métricas, *snapshots* ou saídas de API; tratamento explícito de casos de borda. |
| **REQ-NF-07** | Segurança OLAP/API | Prevenção de *SQL injection* via consultas parametrizadas e *allowlists* explícitas para colunas, métricas, estratos e ordenações. |
| **REQ-NF-08** | Privacidade / Offline | Execução local sem envio de código, dados ou configurações para serviços externos na nuvem; operação local com **Ollama** e **PyTorch**. |
| **REQ-NF-09** | Governança Acadêmica | Correspondência estrita entre nomes de módulos, artefatos, equações, quantis ($P_{10}, P_{50}, P_{90}$) e decomposições ($\Delta \mathbf{y}_{\text{direto}}, \Delta \mathbf{y}_{\text{indireto}}, \Delta \mathbf{y}_{\text{induzido}}$) entre código e artigo. |

---

## 6. Estratégia de Testes, Auditoria Contábil e Limitações Metodológicas

### 6.1 Níveis de Verificação e Validação

1. **Testes Unitários:** Cobrem validação `Pydantic v2`, geração de famílias/firmas/matrizes em $t_0$, regras de cada mercado, fechamento do `SFC_Ledger`, decomposição de impacto, consultas DuckDB, rotas FastAPI, penalidades $\mathcal{L}_{\text{contábil}}$ e $\mathcal{L}_{\text{IO}}$ em PyTorch e parsing estruturado das respostas do Ollama.
2. **Testes de Propriedade e Estresse:** Avaliam invariantes sob entradas extremas ou adversas — populações pequenas ($N_H, N_F$ reduzidos), horizontes curtos e longos, $M=1$ ou múltiplas sementes, choques fiscais/salariais intensos, aperto de crédito e escassez de insumos — verificando $|\sum \text{Fluxos}_t| < 10^{-10}$ e ausência de `NaN`/`inf`.
3. **Testes de Integração Ponta a Ponta:** Executam o fluxo completo (`scenario-generator` $\to$ `economic-engine` $\to$ `economic-scenario` $\to$ `data/results/<experiment_id>/` $\to$ `economic-explorer`), verificando schemas Parquet, integridade do `metadata.json` e repetibilidade exata entre execuções.
4. **Auditoria Sistemática:** Execução recorrente da verificação de invariantes, fronteiras de dependência e coerência com o manuscrito em `paper/`, apoiada por verificações automatizadas (`pytest`, `mypy`, `ruff`) e pelo agente auditor.

### 6.2 Limitações Metodológicas e Interpretação dos Resultados

* **Condicionalidade à Calibração ($t_0$):** As trajetórias quantitativas dependem das escolhas paramétricas iniciais (distribuições de renda e porte, $\text{MPC}_h$, estrutura de insumo-produto, regras fiscais e de crédito) e devem ser interpretadas como cenários estruturais condicionais.
* **Natureza Aproximada das EINNs:** Modelos neurais treinados com penalização contábil oferecem velocidade para exploração e emulação, mas não substituem a auditoria exata do `SFC_Ledger` no motor determinístico para atestar fechamento contábil rigoroso.
* **Papel Auxiliar dos LLMs Locais:** Narrativas e traduções de cenários geradas via **Ollama** apoiam a formulação e a comunicação de resultados, exigindo sempre validação paramétrica e ancoragem nos dados numéricos verificados pelo sistema.