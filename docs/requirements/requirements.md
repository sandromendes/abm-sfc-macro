# Especificação Completa de Requisitos (SRS) — Modelo Híbrido ABM + SFC com Camadas de Aprendizado Profundo e Raciocínio Semântico

**Versão:** 1.0.0

**Escopo:** Plataforma de Simulação Macroeconômica Baseada em Agentes Heterogêneos (ABM), Consistência Estoque-Fluxo (SFC), Orquestração de Monte Carlo, Consulta Analítica OLAP, Redes Neurais Economic-Informed (EINNs) e Agentes LLM Locais

---

## 1. Introdução, Escopo e Fundamentação Metodológica

### 1.1 Finalidade do Documento

Este documento estabelece os requisitos funcionais, não funcionais, contábeis, arquiteturais, experimentais e de governança científica para o sistema híbrido de modelagem macroeconômica. A especificação serve como contrato normativo para a implementação de software (`services/`, `libs/`, `sdks/`), a validação empírica e a redação técnica do manuscrito científico (`paper/`).

### 1.2 Escopo do Sistema

O sistema é concebido como um *pipeline* computacional em estágios desacoplados, composto por quatro módulos operacionais principais e duas camadas complementares de inteligência artificial aplicadas em modo local (*offline-first*):

1. **`scenario-generator`:** Síntese determinística e reprodutível do estado inicial ($t_0$) a partir de parâmetros demográficos, setoriais, fiscais e monetários validados.
2. **`economic-engine`:** Motor numérico in-memory de passo mensal ($t_1 \to t_N$) acoplando agentes heterogêneos (ABM), matriz insumo-produto setorial e contabilidade *Stock-Flow Consistent* (SFC) de soma zero.
3. **`economic-scenario`:** Orquestrador de grades paramétricas (*ParamSweep*) e réplicas estocásticas de Monte Carlo ($M$ sementes por cenário), com execução paralela e persistência colunar contínua em *streaming* (`Apache Parquet` e `JSON`).
4. **`economic-explorer`:** Camada analítica e de visualização composta por motor OLAP em **DuckDB** (leitura direta em disco sem materialização integral em RAM), serviços REST em **FastAPI** e painel interativo em **React** + **TypeScript** + **Tailwind CSS**.
5. **Camada de IA Aplicada (`einn-surrogate` e `llm-analyst`):** Redes neurais em **PyTorch** com penalização contábil e intersetorial na função de perda (*Economic-Informed Neural Networks* — EINNs) e agentes cognitivos locais via **Ollama** para tradução estruturada de cenários e análise qualitativa pós-simulação.

### 1.3 Rigor Metodológico e Premissas de Pesquisa

* **Microfundamentação e Heterogeneidade Estrutural:** A economia é representada por agentes não idênticos: famílias com distribuições assimétricas de renda, propensão marginal a consumir ($\text{MPC}_h$) e transições ocupacionais (`formal`, `informal`, `desempregado`); e firmas segmentadas por porte (`PME` vs. `GRANDE`) e setor (`INDUSTRIA`, `COMERCIO`, `SERVICOS`), interligadas por fluxos intermediários de insumo-produto.
* **Fechamento Contábil SFC sob Desequilíbrio Temporário:** O sistema não pressupõe equilíbrio instantâneo de mercado. Desequilíbrios reais (excesso de oferta, escassez de insumos, racionamento de crédito ou desemprego) são absorvidos por variações em estoques físicos, liquidez, emprego ou preços, mantendo estritamente a identidade contábil de soma zero entre os setores institucionais.
* **Decomposição Analítica de Impacto:** O efeito de choques contrafactuais em relação a uma linha de base deve permitir a decomposição aditiva:

$$\Delta \mathbf{y}_{\text{total}} = \Delta \mathbf{y}_{\text{direto}} + \Delta \mathbf{y}_{\text{indireto}} + \Delta \mathbf{y}_{\text{induzido}}$$



isolando o impulso imediato, a propagação intersetorial via insumo-produto e a realimentação via renda, emprego e consumo das famílias.
* **Reprodutibilidade Científica:** Todo experimento deve ser determinístico dado um identificador (`experiment_id`), semente inicial (`seed_t0`), semente mestra (`master_seed`), grade paramétrica e versão de código/schema rastreável.

---

## 2. Arquitetura Geral e Contratos de Dados

### 2.1 Fronteiras de Isolamento entre Camadas

* **REQ-ARQ-01 (Desacoplamento por Artefatos Imutáveis):** A comunicação entre estágios principais deve ocorrer por contratos tipados (`Pydantic v2` e schemas `Apache Arrow`/`Parquet`) e arquivos imutáveis em disco (`agents_t0.parquet`, `config.json`, `metadata.json`, `metrics.parquet`, `snapshots.parquet`).
* **REQ-ARQ-02 (Execução do Motor em Memória):** O `economic-engine` deve executar o ciclo mensal $t_1 \to t_N$ inteiramente na memória RAM, sem realizar operações de leitura ou escrita em disco dentro de `SimulationRunner.step()` nem importar dependências de API web, banco OLAP, PyTorch ou Ollama.
* **REQ-ARQ-03 (Consulta OLAP Fora da Memória Integral):** O `economic-explorer` deve delegar agregações, quantis e filtros aos arquivos Parquet diretamente via **DuckDB**, evitando carregar bases completas de Monte Carlo integralmente na RAM da aplicação.
* **REQ-ARQ-04 (Isolamento da Camada de IA):** Modelos LLM locais (`Ollama`) não podem alterar diretamente estados internos, saldos contábeis ou equações durante a execução do motor numérico; toda entrada paramétrica deve passar por validação tipada antes da simulação.

### 2.2 Especificação dos Contratos de Dados

| Artefato / Contrato | Localização Típica | Formato | Responsável | Conteúdo e Garantia Estrutural |
| --- | --- | --- | --- | --- |
| **Configuração de Entrada** | `configs/` e `data/t0/<id>/config.json` | JSON | `scenario-generator` / `libs/contracts` | Parâmetros validados via `Pydantic v2`, `seed_t0`, hash SHA-256 canônico da configuração, versão de schema e código. |
| **Estado Inicial ($t_0$)** | `data/t0/<id>/agents_t0.parquet` | Apache Parquet | `scenario-generator` | População inicial de famílias ($N_H$) e firmas ($N_F$), atributos demográficos, setoriais, de porte, renda/faturamento, caixa, estoques e $\text{MPC}_h$. |
| **Metadados do Experimento** | `data/results/<exp_id>/metadata.json` | JSON | `economic-scenario` | `experiment_id`, `master_seed`, `seed_t0`, grade $\Theta$, mapeamento de sementes $s_{k,m}$, timestamps, versão e resumo de auditoria SFC. |
| **Métricas Macro-Setoriais** | `data/results/<exp_id>/metrics.parquet` | Apache Parquet | `economic-scenario` | Séries mensais por `(experiment_id, scenario_id, seed, month)`: produto, inflação, desemprego, informalidade, salários, saldo fiscal e resíduo SFC. |
| **Snapshots de Agentes/Estratos** | `data/results/<exp_id>/snapshots.parquet` | Apache Parquet | `economic-scenario` | Estados periódicos desagregados por estrato de renda, porte (`PME`/`GRANDE`) e setor para análise distributiva e decomposição de impacto. |

---

## 3. Requisitos Funcionais por Módulo

### 3.1 Módulo 1: `scenario-generator` (Síntese de Insumos e Estado Inicial $t_0$)

* **REQ-SG-01 (Validação Paramétrica):** Validar todos os parâmetros demográficos, setoriais, fiscais, monetários e de matriz insumo-produto via `Pydantic v2` antes de alocar estruturas, rejeitando valores fora de domínio e calculando o hash canônico da configuração.
* **REQ-SG-02 (Geração de Famílias Heterogêneas):** Sintetizar $N_H$ famílias com renda inicial seguindo mistura de núcleo Log-Normal e cauda superior de Pareto, propensão marginal a consumir $\text{MPC}_h \in (0, 1]$ coerente com renda e liquidez, ativos líquidos iniciais e condição ocupacional (`formal`, `informal`, `desempregado`).
* **REQ-SG-03 (Geração de Firmas e Estrutura Produtiva):** Sintetizar $N_F$ firmas segmentadas em `PME` ou `GRANDE` e nos setores `INDUSTRIA`, `COMERCIO` e `SERVICOS`, com receita/escala base, caixa inicial, inventário inicial, folha/custos unitários e coeficientes técnicos de insumo-produto.
* **REQ-SG-04 (Parametrização Institucional em $t_0$):** Definir regras fiscais (alíquotas sobre renda, consumo e folha), salário mínimo, parâmetros de transferência e condições iniciais do sistema financeiro (taxa básica de juros e regras de crédito).
* **REQ-SG-05 (Persistência Atômica de $t_0$):** Exportar `agents_t0.parquet` com schema tipado e `config.json` de forma atômica, garantindo reprodutibilidade bit-a-bit para a mesma `seed_t0`.

### 3.2 Módulo 2: `economic-engine` (Motor Mensal ABM + Insumo-Produto + SFC em RAM)

* **REQ-EE-01 (Carregamento em Memória):** Carregar `agents_t0.parquet` e `config.json` em estruturas vetorizadas/em memória (`NumPy` / `Polars` / estruturas de domínio) no início da trajetória, sem I/O de disco durante o laço mensal $t_1 \to t_N$.
* **REQ-EE-02 (Dinâmica das Firmas):** Em cada passo mensal $t_k$, calcular produção planejada, precificação (*mark-up* sobre custos), demanda por insumos intermediários conforme a matriz insumo-produto e decisões de contratação, demissão ou ajuste de horas/salários.
* **REQ-EE-03 (Dinâmica do Mercado de Trabalho):** Processar oferta e demanda de trabalho, pisos salariais (incluindo salário mínimo), massa salarial e transições entre `formal`, `informal` e `desempregado`.
* **REQ-EE-04 (Dinâmica do Mercado de Bens e Insumos):** Executar consumo das famílias (segundo $\text{MPC}_h$ e restrições de liquidez), compras governamentais, fluxos intersetoriais, variação de estoques físicos e atualização do índice de preços/inflação.
* **REQ-EE-05 (Dinâmica Fiscal e Financeira):** Apurar tributos, transferências, saldo fiscal, depósitos, concessão/racionamento de crédito (com sensibilidade diferenciada para PMEs vs. grandes firmas) e encargos de juros.
* **REQ-EE-06 (Livro-Razão SFC de Soma Zero):** Validar a cada passo mensal que a matriz de fluxos e balanços dos setores institucionais (famílias, firmas, governo, sistema financeiro e setor externo, quando aplicável) fecha em soma zero dentro da tolerância numérica exigida.
* **REQ-EE-07 (Suporte à Decomposição de Impacto):** Disponibilizar dados e métodos que permitam apurar $\Delta \mathbf{y}_{\text{total}}$, $\Delta \mathbf{y}_{\text{direto}}$, $\Delta \mathbf{y}_{\text{indireto}}$ e $\Delta \mathbf{y}_{\text{induzido}}$, bem como cortes por porte (`PME` vs. `GRANDE`), setor e estrato de renda.

### 3.3 Módulo 3: `economic-scenario` (Orquestração, Monte Carlo e Streaming Parquet)

* **REQ-SC-01 (Varredura Paramétrica e Sementes):** Gerar grades de cenários contrafactuais $\Theta = \{\theta_1, \dots, \theta_K\}$ e derivar sementes determinísticas independentes $s_{k,m}$ para $m \in \{1, \dots, M\}$ réplicas a partir de `master_seed` via `numpy.random.SeedSequence`.
* **REQ-SC-02 (Execução Paralela Isolada):** Executar réplicas e cenários em processos isolados sobre o `economic-engine`, controlando threads numéricas para evitar contenção de CPU e mantendo estado isolado por *worker*.
* **REQ-SC-03 (Gravação Contínua em Streaming):** Persistir incrementalmente `metrics.parquet` e `snapshots.parquet` via `pyarrow.parquet.ParquetWriter` (com compressão configurada, ex.: `zstd` ou `snappy`) em `data/results/<experiment_id>/`, evitando acúmulo irrestrito de trajetórias em RAM.
* **REQ-SC-04 (Registro de Metadados e Integridade):** Gravar `metadata.json` contendo `experiment_id`, `seed_t0`, `master_seed`, grade $\Theta$, mapa de sementes $s_{k,m}$, versão do código/schema, resumo da auditoria SFC e status de conclusão, garantindo fechamento seguro de *writers* em falhas ou interrupções.

### 3.4 Módulo 4: `economic-explorer` (Consulta OLAP, API e Visualização)

* **REQ-EX-01 (Consultas OLAP Diretas via DuckDB):** Executar consultas SQL parametrizadas diretamente sobre os arquivos `.parquet` em `data/results/<experiment_id>/` usando **DuckDB** com *predicate pushdown* e seleção explícita de colunas, sem carregar bases completas em memória.
* **REQ-EX-02 (Cálculo de Incerteza e Impacto):** Calcular quantis empíricos ($P_{10}, P_{25}, P_{50}, P_{75}, P_{90}$), médias, dispersão e decomposições de impacto ($\Delta \mathbf{y}_{\text{direto}}$, $\Delta \mathbf{y}_{\text{indireto}}$, $\Delta \mathbf{y}_{\text{induzido}}$) por cenário, mês, setor e porte.
* **REQ-EX-03 (Endpoints REST em FastAPI):** Expor rotas tipadas com `Pydantic v2` para listagem de experimentos, séries agregadas (`/api/v1/analytics`), bandas de Monte Carlo (`/api/v1/monte-carlo`), análise de impacto (`/api/v1/impact-analysis`) e auditoria contábil SFC (`/api/v1/sfc-audit`).
* **REQ-EX-04 (Interface Analítica em React):** Fornecer componentes visuais em **React** + **TypeScript** + **Tailwind CSS** para inspeção de trajetórias e faixas de incerteza (`MonteCarloChart`), decomposição de políticas e heterogeneidade (`PolicyImpactPanel`) e consistência contábil (`SFCBalanceView`).

### 3.5 Camada de IA Aplicada (`einn-surrogate` e `llm-analyst`)

* **REQ-AI-01 (Redes Neurais Economic-Informed — EINNs):** Implementar modelos em **PyTorch** sobre `metrics.parquet` e `snapshots.parquet` cuja função de perda inclua termos de penalização estrutural para identidades contábeis SFC ($\mathcal{L}_{\text{contábil}}$) e conservação/estrutura insumo-produto ($\mathcal{L}_{\text{IO}}$), reportando separadamente o erro preditivo e os resíduos estruturais.
* **REQ-AI-02 (Agentes LLM Locais via Ollama):** Integrar modelos locais via **Ollama** (ex.: `qwen3:30b-a3b`) com validação estrita de saída via `Pydantic` para (a) traduzir descrições qualitativas de políticas em parâmetros estruturados sujeitos à validação do `scenario-generator` e (b) gerar sínteses interpretativas baseadas estritamente em métricas, quantis, decomposições de impacto e auditorias SFC extraídas do sistema.

---

## 4. Requisitos Não Funcionais

### 4.1 Desempenho e Escalabilidade

* **REQ-NFR-01 (Ausência de Gargalo de I/O no Loop Mensal):** Zero chamadas de escrita em disco dentro do passo mensal $t_1 \to t_N$ do `economic-engine`.
* **REQ-NFR-02 (Eficiência de Memória na Orquestração e OLAP):** O uso de memória deve permanecer previsível durante simulações de Monte Carlo com múltiplas sementes e horizontes mensais extensos, utilizando gravação em *streaming* no `economic-scenario` e leitura colunar filtrada no `DuckDB`.
* **REQ-NFR-03 (Controle de Concorrência Numérica):** O paralelismo entre processos no `economic-scenario` deve evitar *oversubscription* de threads em bibliotecas numéricas (`BLAS`/`OpenMP`).

### 4.2 Determinismo, Reprodutibilidade e Rastreabilidade

* **REQ-NFR-04 (Reprodutibilidade Bit-a-Bit):** Dada a mesma `seed_t0` e a mesma `master_seed` com a mesma configuração e versão de código, execuções repetidas devem produzir resultados numéricos idênticos.
* **REQ-NFR-05 (Proibição de Aleatoriedade Global Implícita):** É vedado o uso de geradores aleatórios globais não semeados (`random` global ou `np.random.seed()`); todo fluxo aleatório deve usar `numpy.random.Generator` ou `SeedSequence`.
* **REQ-NFR-06 (Rastreabilidade de Experimentos):** Todo conjunto de resultados em `data/results/<experiment_id>/` deve ser autocontido quanto à sua origem paramétrica e de sementes por meio de `metadata.json` e `config.json`.

### 4.3 Confiabilidade, Segurança e Privacidade

* **REQ-NFR-07 (Segurança Numérica):** Nenhuma trajetória válida pode propagar `NaN` ou `±inf` silenciosamente; divisões por zero e limites de domínio devem ser tratados explicitamente.
* **REQ-NFR-08 (Segurança de Consultas OLAP):** Consultas executadas no `DuckDB` a partir de parâmetros da API devem usar consultas parametrizadas ou *allowlists* estritas de colunas/métricas/cenários, prevenindo *SQL injection*.
* **REQ-NFR-09 (Execução Local / Offline-First):** As camadas de simulação, análise OLAP, EINNs e agentes LLM (`Ollama`) devem funcionar localmente sem dependência de serviços externos na nuvem nem envio de código ou dados para terceiros.

### 4.4 Manutenibilidade e Alinhamento Acadêmico

* **REQ-NFR-10 (Tipagem e Padrões de Código):** O código Python deve ser tipado, modular e testável com `pytest`, e as interfaces TypeScript/React devem compilar sem erros de tipo.
* **REQ-NFR-11 (Coerência Código–Manuscrito):** Nomes de módulos, artefatos, variáveis de decomposição ($\Delta \mathbf{y}_{\text{direto}}, \Delta \mathbf{y}_{\text{indireto}}, \Delta \mathbf{y}_{\text{induzido}}$) e quantis ($P_{10}, P_{50}, P_{90}$) devem manter correspondência inequívoca entre o código, a documentação em `docs/` e o artigo em `paper/`.

---

## 5. Invariantes Contábeis, Critérios de Aceitação e Verificação

### 5.1 Invariantes Obrigatórias

1. **Identidade SFC de Soma Zero:** Em todo mês $t_k$ e em toda semente $s_{k,m}$, a soma algébrica dos fluxos financeiros líquidos entre os setores institucionais deve satisfazer $\vert{}\sum \text{Fluxos}_t\vert{} < 10^{-10}$.
2. **Consistência de Estoque e Fluxo:** Os estoques ao final do período $t_k$ devem refletir exatamente os estoques em $t_{k-1}$ ajustados pelos fluxos líquidos e reavaliações previstas no modelo.
3. **Confiabilidade das EINNs:** Modelos treinados com $\mathcal{L}_{\text{total}}$ devem registrar explicitamente tanto o erro de previsão quanto os resíduos de violação contábil ($\mathcal{L}_{\text{contábil}}$) e intersetorial ($\mathcal{L}_{\text{IO}}$).

### 5.2 Estratégia de Verificação e Testes

* **Testes Unitários:** Validação de schemas `Pydantic v2`, distribuições em $t_0$, regras de mercados, decomposição de impacto, consultas DuckDB, endpoints FastAPI e penalidades da função de perda em PyTorch.
* **Testes de Propriedade e Estresse:** Execução sob choques severos (choques fiscais/salariais, aperto de crédito, gargalos de insumos e variações extremas de parâmetros) e tamanhos reduzidos/grandes de amostra para verificar a preservação do invariante SFC e ausência de `NaN`/`inf`.
* **Testes de Integração Ponta a Ponta:** Execução completa `scenario-generator` $\to$ `economic-engine` $\to$ `economic-scenario` $\to$ artefatos Parquet/JSON $\to$ `economic-explorer`, incluindo verificação de reprodutibilidade bit-a-bit entre execuções repetidas.
* **Auditoria Contínua:** Validação periódica por auditoria dedicada (`sfc-auditor-and-test-verifier`) e pipelines de CI verificando testes, checagens estáticas e aderência ao manuscrito.

---

## 6. Riscos Metodológicos e Limitações do Modelo

* **Sensibilidade à Calibração Inicial ($t_0$):** Resultados quantitativos dependem da calibração de $N_H$, $N_F$, distribuições de renda/porte, $\text{MPC}_h$ e coeficientes da matriz insumo-produto; portanto, devem ser interpretados como cenários estruturais condicionais.
* **Aproximação Emuladora das EINNs:** Redes neurais com restrição contábil aceleram análises exploratórias e emulação, mas não substituem a verificação exata do `SFC_Ledger` no `economic-engine` para afirmações contábeis definitivas.
* **Limitações Interpretativas dos LLMs Locais:** Saídas textuais geradas via `Ollama` são auxiliares para formulação de cenários e síntese qualitativa, devendo sempre ser auditadas frente aos dados numéricos tabulados e aos resultados do motor.