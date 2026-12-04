# `abm-sfc-macro`: Ambiente Macroeconômico Virtual Controlado Híbrido (ABM + SFC + SDE + EINNs + LLMs)

[![DOI](https://zenodo.org/badge/github/1483296531.svg)](https://doi.org/10.5281/zenodo.24846830)
[![ORCID](https://img.shields.io/badge/ORCID-0009--0009--0909--7391-A6CE39?logo=orcid&logoColor=white)](https://orcid.org/0009-0009-0909-7391)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT%20%2F%20CC--BY--4.0-teal.svg)](#licença-e-governança-de-ciência-aberta)
[![FAIR Principles](https://img.shields.io/badge/Research_Software-FAIR_Compliant-blueviolet.svg)](#reprodutibilidade-científica-e-princípios-fair)

---

## 1. Resumo Científico e Escopo da Investigação

O repositório **`abm-sfc-macro`** materializa a infraestrutura computacional e o manuscrito científico de um **ambiente macroeconômico virtual controlado** projetado para representar, simular e auditar o **fluxo circular de renda completo** de uma economia aberta, monetária e heterogênea sob incerteza profunda.

Superando as limitações estruturais dos modelos tradicionais de Equilíbrio Geral Calculável (CGE) determinísticos e dos modelos Dinâmicos Estocásticos de Equilíbrio Geral (DSGE) linearizados em torno de um estado estacionário, este arcabouço integra cinco paradigmas metodológicos em um pipeline unificado:

1. **Contabilidade Macroeconômica *Stock-Flow Consistent* (SFC):** Imposição de fechamento contábil estrito de soma zero entre fluxos monetários/financeiros e estoques patrimoniais ao longo de cinco setores institucionais (`HOUSEHOLDS`, `FIRMS`, `GOVERNMENT`, `BANK` e `EXTERNAL`), consolidados em uma Matriz de Contabilidade Social (SAM) dinâmica e auditados continuamente pelo livro-razão `SFCLedger` ($\varepsilon_{\text{SFC}} \le 10^{-8}$).
2. **Modelagem Baseada em Agentes Heterogêneos (ABM):** Dinâmica mensal fora do equilíbrio ($t_1 \to t_N$) com famílias assimétricas (distribuições de renda Log-Normal com cauda superior de Pareto, propensões marginais a consumir diferenciadas $\text{MPC}_h$ e segmentação entre emprego formal, informalidade e desemprego) e firmas heterogêneas por porte (PMEs vs. grandes corporações) e setor (*Comércio*, *Serviços* e *Indústria*) interligadas via matriz insumo-produto.
3. **Processos Estocásticos Contínuos e com Saltos (*Jump-Diffusion*):** Modelagem de flutuações difusivas brownianas (processos de Wiener) combinadas a eventos discretos de cauda e rupturas estruturais governados por processos de contagem de Poisson.
4. **Redes Neurais Informadas pela Economia (EINNs):** Arquiteturas profundas (LSTM e *Temporal Fusion Transformers*) treinadas em PyTorch sob funções de perda compostas (*Economic-Informed Loss*) que penalizam desvios das identidades macroeconômicas agregadas e das restrições orçamentárias fiscais.
5. **Agentes Cognitivos Baseados em LLMs:** Camada de raciocínio semântico isolada do núcleo contábil para interpretação de comunicações institucionais, estresse de expectativas narrativas e diagnóstico interpretativo de cenários contrafactuais.

> **Propósito Científico e Institucional:** Este laboratório computacional não trata a economia como um sistema mecânico espelhado em tempo real, mas como um ambiente controlado, calibrado e rigorosamente auditável para produzir avaliações coerentes do comportamento econômico sob diferentes regimes e choques, fornecendo ao poder público um instrumento técnico transparente para apoiar decisões orientadas ao bem-estar coletivo.

---

## 2. Arquitetura Modular e Contratos de Dados

O sistema foi concebido sob fronteiras explícitas de responsabilidade, separando a síntese determinística do estado inicial ($t_0$), a execução mensal em memória principal (RAM), a orquestração paralela de Monte Carlo com persistência colunar atômica e a consulta analítica OLAP sem materialização integral em memória:

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ 1. scenario-generator (t0)                                                   │
│    Síntese determinística via Pydantic/CLI/Web:                              │
│    HouseholdGenerator (Log-Normal/Pareto) · FirmGenerator · GovernmentConfig │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │ agents_t0.parquet + config.json
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ 2. economic-engine (Execução em RAM: t1 -> tN)                               │
│    SimulationRunner · Labor Market · Goods Market · Matriz Insumo-Produto    │
│    Auditoria contábil de soma zero: SFCLedger (sfc_violations_count == 0)    │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │ Trajetórias em RAM + CRN (PCG64)
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ 3. economic-scenario (Orquestração Paralela & Streaming)                     │
│    ExperimentOrchestrator · ParamSweep · Seed Variation · ImpactDecomposer   │
│    Persistência atômica: metadata.json · metrics.parquet · snapshots.parquet │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │ Artefatos Colunares (zstd)
                                       ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ 4. economic-explorer (Consulta OLAP & Visualização Executiva)                │
│    DuckDB (OLAP direto em disco) · FastAPI (/api/v1/*) · React (P10-P90)     │
└──────────────────────────────────────────────────────────────────────────────┘

```

### Garantias Metodológicas e Computacionais

* **Reprodutibilidade Bit a Bit (`SeedSequence` + `PCG64`):** Particionamento hierárquico de sementes por meio do `SubstreamRNGPool` e `SeedRegistry`, isolando canais estocásticos (`labor`, `consumption`, `io`, `credit`) e viabilizando pareamento contrafactual sob **Números Aleatórios Comuns (*Common Random Numbers*, CRN)**.
* **Decomposição Telescópica de Impactos:** Controle seletivo de canais (`ChannelLockContext`) e cálculo pareado via `ImpactDecomposer` assegurando o fechamento aditivo exato entre efeito total, direto, indireto (cadeia insumo-produto) e induzido (renda e consumo familiar):

$$\Delta \mathbf{y}_{\text{total}} = \Delta \mathbf{y}_{\text{direto}} + \Delta \mathbf{y}_{\text{indireto}} + \Delta \mathbf{y}_{\text{induzido}}$$

* **Auditabilidade Contábil (`SFCLedger`):** Liquidação obrigatória de cada passo mensal $t_k$ por meio de partidas dobradas entre os cinco setores institucionais, bloqueando qualquer execução cuja discrepância exceda a tolerância $\varepsilon_{\text{SFC}}$.

---

## 3. Estrutura do Repositório

```text
abm-sfc-macro/
├── config/                               # Configurações JSON do experimento e catálogo de cenários
│   ├── base/
│   │   └── default_scenarios.json        # Configuração base (t0, parâmetros, matriz IO e cenários)
│   └── experiments/
│       └── scenarios_catalog.json        # Catálogo de choques e varreduras contrafactuais
├── docs/
│   └── db/
│       └── duckdb_analysis.md            # Guia prático de consultas SQL e leitura dos Parquets no DuckDB
├── libs/                                 # Bibliotecas compartilhadas instaladas em modo editável (-e)
│   ├── contracts/                        # Esquemas tipados (Pydantic), enums e contratos de dados
│   ├── io_utils/                         # SeedRegistry, SubstreamRNGPool, Parquet/zstd e DuckDB
│   ├── sfc_core/                         # Motor ABM+SFC, SFCLedger, mercados e ImpactDecomposer
│   └── economic_scenario/                # Utilitários/biblioteca compartilhada de cenários
├── services/                             # Serviços desacoplados e CLIs do pipeline
│   ├── scenario-generator/               # Síntese populacional e empresarial inicial (t0)
│   ├── economic-engine/                  # Motor de simulação mensal em RAM (InMemoryABMSFCEngine)
│   ├── economic-scenario/                # Orquestrador de varreduras Monte Carlo (CLI)
│   ├── einn-surrogate/                   # Modelos substitutos informados pela economia (PyTorch)
│   └── llm-analyst/                      # Análise semântica e estresse de narrativas via LLMs
├── sdks/
│   └── python-client/                    # Cliente Python para consumo programático dos serviços
├── scripts/
│   ├── run_simulation.ps1                # Orquestrador reproduzível no Windows (PowerShell)
│   └── compile_paper_tables.py           # Extração via DuckDB para tabelas LaTeX em paper/tables/
├── tests/                                # Testes de integração ponta a ponta e de propriedade (SFC/CRN)
├── data/
│   ├── t0/                               # Estados iniciais gerados (ex.: baseline_t0)
│   └── results/                          # Saídas de experimentos (metadata.json, metrics.parquet, snapshots.parquet)
├── paper/                                # Código-fonte modular do artigo científico em LaTeX
│   ├── main.tex                          # Documento mestre orquestrador
│   ├── preamble.tex                      # Pacotes, tipografia, TikZ e configurações de layout
│   ├── macros.tex                        # Notação matemática e identificadores padronizados
│   ├── sections/                         # Seções modulares (00_abstract.tex .. 08_conclusion.tex)
│   ├── figures/                          # Diagramas vetoriais TikZ e figuras arquiteturais
│   ├── tables/                           # Tabelas estruturais e matrizes compiladas por scripts
│   └── 99_references.tex                 # Referências bibliográficas consolidadas
├── pyproject.toml                        # Metadados do projeto raiz e configuração do pytest
├── CITATION.cff                          # Metadados formais de citação acadêmica (GitHub / Zenodo)
└── README.md                             # Documentação científica e guia de reprodução

```

---

## 4. Requisitos e Instalação do Ambiente

### 4.1. Requisitos de Sistema

* **Interpretador:** Python `3.11` ou superior (testado em Python `3.11`–`3.14` no Windows).
* **Hardware Recomendado:** Processador multi-core para paralelização de réplicas de Monte Carlo; mínimo de 16 GB de RAM (recomendado 32 GB para varreduras extensas de cenários e treinamento local de EINNs).
* **Dependências Opcionais:**
* Aceleração GPU (CUDA) para treinamento de modelos LSTM/TFT em PyTorch;
* Servidor local de inferência (**Ollama** ou **vLLM**) para execução da bateria de estresse de expectativas via agentes LLM;
* Distribuição TeX (TeX Live / MiKTeX) ou editor compatível (TexPage / Overleaf) para compilação do manuscrito em `paper/`.



### 4.2. Instalação Reproduzível

1. **Clonar o repositório:**
```bash
git clone https://github.com/sandromendes/abm-sfc-macro.git
cd abm-sfc-macro

```


2. **Criar e ativar um ambiente virtual isolado:**
* **Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

```


* **Linux / macOS / Git Bash:**
```bash
python -m venv .venv
source .venv/bin/activate

```




3. **Padronizar os `pyproject.toml` dos subpacotes com `hatchling`:**
* Cada pacote em `libs/`, `services/` e `sdks/` deve ter seu próprio `pyproject.toml` com `hatchling` configurando `packages = ["src/<pacote>"]` (sem caminhos `readme` apontando para fora da pasta do subpacote).
* Evite colisão de nomes de distribuição no `pip` entre `libs\economic_scenario` e `services\economic-scenario` (ex.: `economic-scenario-lib` e `economic-scenario-service`), e declare as dependências internas pelos nomes exatos dos pacotes do monorepo.


4. **Instalar a raiz, bibliotecas, serviços e SDK em modo editável:**
* **Windows (PowerShell — use crase ``` para quebra de linha):**
```powershell
python -m pip install --upgrade pip
python -m pip install -e . `
  -e .\libs\contracts `
  -e .\libs\io_utils `
  -e .\libs\sfc_core `
  -e .\libs\economic_scenario `
  -e .\services\scenario-generator `
  -e .\services\economic-engine `
  -e .\services\economic-scenario `
  -e .\services\einn-surrogate `
  -e .\services\llm-analyst `
  -e .\sdks\python-client

```


* **Linux / macOS / Git Bash:**
```bash
python -m pip install --upgrade pip
pip install -e . \
  -e ./libs/contracts \
  -e ./libs/io_utils \
  -e ./libs/sfc_core \
  -e ./libs/economic_scenario \
  -e ./services/scenario-generator \
  -e ./services/economic-engine \
  -e ./services/economic-scenario \
  -e ./services/einn-surrogate \
  -e ./services/llm-analyst \
  -e ./sdks/python-client

```





---

## 5. Verificação de Invariantes, Testes e Orquestração no Windows

A validação empírica e computacional do ambiente no Windows (Python 3.14) foi estruturada em torno de quatro eixos de confiabilidade metodológica:

1. **Invariância de Tipos e Domínio de Sementes (`io_utils`):** A camada de utilitários de I/O consolida a derivação determinística de sementes via `SeedRegistry` e `SubstreamRNGPool` (`PCG64`), expondo `derive_scenario_seeds` em formato de mapeamento compatível com esquemas `Pydantic` (`ExperimentMetadata`) e restringindo os valores persistidos ao intervalo positivo de inteiros assinados de 64 bits (`int64`, via máscara `& 0x7FFF_FFFF_FFFF_FFFF`). Essa restrição evita *overflow* na serialização colunar do `PyArrow` (`StreamingParquetSink`) ao converter sementes pseudoaleatórias de 64 bits não assinados (`uint64`).
2. **Coerência de Caminhos e Resolução de Módulos em Monorepo:** A instalação em modo editável (`pip install -e`) dos subpacotes em `libs/`, `services/` e `sdks/` e a padronização das importações em `io_utils` eliminam ambiguidades de resolução entre pacotes internos e asseguram a execução reprodutível tanto em sessões interativas quanto em processos paralelos (`ProcessPoolExecutor`).
3. **Verificação Experimental por Testes de Integração e de Propriedade (`pytest`):** A suíte automatizada avalia o fluxo completo desde a síntese do estado inicial $t_0$ até a persistência em Parquet e a consulta analítica em DuckDB (`tests\integration\test_end_to_end_pipeline.py`), além de propriedades de consistência contábil *Stock-Flow Consistent* e reprodutibilidade de sementes (`tests\property\test_sfc_and_seeds.py`).
4. **Orquestração Reprodutível e Controle de Falhas (`scripts\run_simulation.ps1`):** O script PowerShell encadeia as etapas do pipeline (`tests`, `t0`, `impact`, `montecarlo` e `tables`) sob `$ErrorActionPreference = "Stop"` e verificação explícita de códigos de saída (`$LASTEXITCODE`), enviando verificações Python via *stdin* (*here-string*) para evitar conflitos de *parsing* de aspas no shell e garantir interrupção imediata diante de qualquer falha.

---

## 6. Protocolo de Execução e Reprodução dos Experimentos

### Etapa 1: Executar a Suíte de Testes Automatizados

Valide integração ponta a ponta, derivação determinística de sementes, escrita em Parquet/DuckDB e consistência SFC:

```powershell
pytest -v

```

### Etapa 2: Gerar o Estado Inicial Determinístico ($t_0$)

Gera `agents_t0.parquet` e `config.json` em `data\t0\baseline_t0` a partir do arquivo de configuração:

```powershell
.\scripts\run_simulation.ps1 -Stage t0 -Seed 42

```

Chamada direta equivalente via CLI:

```powershell
python -m scenario_generator.cli `
  --config config\base\default_scenarios.json `
  --out-dir data\t0\baseline_t0 `
  --seed-t0 42

```

### Etapa 3: Executar a Varredura de Cenários / Monte Carlo

Inspecione os parâmetros aceitos pela CLI de cenários sempre que necessário:

```powershell
python -m economic_scenario.cli --help

```

Execute a varredura de cenários sobre o estado $t_0$ gerado, persistindo `metadata.json`, `metrics.parquet` e `snapshots.parquet`:

```powershell
python -m economic_scenario.cli `
  --t0-dir data\t0\baseline_t0 `
  --sweep config\base\default_scenarios.json `
  --out-dir data\results\exp_baseline `
  --master-seed 20261201

```

Ou utilize o orquestrador PowerShell:

```powershell
.\scripts\run_simulation.ps1 -Stage montecarlo -BaseSeed 20261201 -SkipTests

```

### Etapa 4: Auditar os Resultados e Consultar via DuckDB

Verifique o `sfc_max_abs_imbalance` em `metadata.json` e consulte os arquivos Parquet diretamente com DuckDB (sem precisar entrar na pasta de resultados; utilize *here-string* `| python -` no PowerShell para evitar conflito de aspas ou cmdlets):

```powershell
@'
import json
from pathlib import Path
import duckdb

exp_dir = Path(r"data\results\exp_baseline")
meta = json.loads((exp_dir / "metadata.json").read_text(encoding="utf-8"))
print("sfc_max_abs_imbalance:", meta.get("sfc_max_abs_imbalance"))
print("scenarios:", meta.get("scenarios"))
print("n_seeds:", meta.get("n_seeds"), "| months:", meta.get("months"))

con = duckdb.connect()
print("\nResumo metrics.parquet:")
print(con.sql(f"SELECT COUNT(*) AS rows, COUNT(DISTINCT scenario_id) AS n_scenarios FROM read_parquet('{exp_dir / \"metrics.parquet\"}')").df())
print("\nResumo snapshots.parquet:")
print(con.sql(f"SELECT COUNT(*) AS rows FROM read_parquet('{exp_dir / \"snapshots.parquet\"}')").df())
'@ | python -

```

Caso utilize o CLI interativo do DuckDB (`duckdb`), você também pode executar consultas SQL diretamente sobre o caminho do arquivo Parquet:

```sql
DESCRIBE SELECT * FROM 'data/results/exp_baseline/metrics.parquet';
DESCRIBE SELECT * FROM 'data/results/exp_baseline/snapshots.parquet';
SELECT COUNT(*) AS total_rows FROM 'data/results/exp_baseline/metrics.parquet';

```

Para consultas analíticas adicionais, auditoria temporal de `sfc_imbalance`, comparação entre cenários, cortes setoriais em `snapshots.parquet` e exemplos interpretados, consulte [`docs/db/duckdb_analysis.md`](https://www.google.com/search?q=docs/db/duckdb_analysis.md).

### Etapa 5: Compilação de Tabelas LaTeX e Consulta OLAP

* **Compilação de tabelas LaTeX para o artigo:**
```powershell
python scripts\compile_paper_tables.py `
  --experiment-dir data\results\exp_baseline `
  --output-tex paper\tables\tab_results_matrix.tex

```


* **Inicialização da API analítica (`economic-explorer`):**
```powershell
uvicorn economic_explorer.api:app --host 127.0.0.1 --port 8000

```


Endpoints principais:
* `GET /api/v1/analytics` — Séries temporais agregadas e indicadores macroeconômicos;
* `GET /api/v1/impact-analysis` — Decomposição telescópica (direto, indireto e induzido);
* `GET /api/v1/monte-carlo` — Bandas quantílicas ($P_{10}$, $P_{50}$ e $P_{90}$) e métricas de risco de cauda;
* `GET /api/v1/sfc-balance` — Auditoria contábil intersetorial e verificação de violações SFC.



---

## 7. Compilação do Manuscrito Científico (`paper/`)

O manuscrito em LaTeX está organizado de forma modular em `paper/` para facilitar o controle de versão e a atualização automatizada de tabelas e figuras:

```bash
cd paper
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode main.tex

```

*(Alternativamente, os arquivos de `paper/` podem ser carregados diretamente no **TexPage** ou **Overleaf**, definindo `main.tex` como documento principal).*

---

## 8. Reprodutibilidade Científica e Princípios FAIR

Este projeto segue rigorosamente os princípios **FAIR** (*Findable, Accessible, Interoperable, Reusable*) para software e dados de pesquisa:

* **Rastreabilidade de Metadados:** Cada diretório de saída em `data\results\<experiment_id>\` registra em `metadata.json` a semente inicial (`seed_t0`), a semente mestra (`master_seed`), o mapa de sementes por cenário (`seed_map`), o desbalanceamento máximo contábil (`sfc_max_abs_imbalance`) e os parâmetros completos do experimento.
* **Formato Aberto e Interoperável:** Os artefatos tabulares são persistidos em **Apache Parquet** com compressão `zstd` e tipagem estrita, permitindo leitura imediata em Python, R, Julia ou SQL via **DuckDB**.
* **Arquivamento Imutável (GitHub + Zenodo):** Cada marco experimental ou versão submetida do artigo é publicada como uma *Release* versionada no GitHub e arquivada automaticamente no **Zenodo** com emissão de Identificador de Objeto Digital (DOI) persistente.

---

## 9. Como Citar Este Trabalho

Caso utilize este código, a arquitetura metodológica ou os artefatos experimentais em sua pesquisa, cite o repositório/software e o manuscrito associado:

### BibTeX

```bibtex
@software{araujo2026abmsfc,
  author       = {de Araújo, José Sandro Rogério Mendes},
  title        = {{abm-sfc-macro: Ambiente Macroeconômico Virtual Controlado Híbrido Integrando ABM, Contabilidade Stock-Flow Consistent, SDEs, EINNs e Agentes Baseados em LLMs}},
  year         = {2026},
  publisher    = {Zenodo},
  version      = {v0.1.0-alpha},
  doi          = {10.5281/zenodo.24846832},
  url          = {https://doi.org/10.5281/zenodo.24846830}
}

```

> **Nota sobre Identificadores:** O DOI específico desta versão preliminar (`v0.1.0-alpha`) é `10.5281/zenodo.24846832`, e o *Concept DOI* do repositório é `10.5281/zenodo.24846830`. Mantenha esses identificadores alinhados com o arquivo `CITATION.cff` e com o cabeçalho de `paper/main.tex` a cada nova *release* publicada no Zenodo.

---

## 10. Autor e Governança

- **Autor e Titular dos Direitos Autorais:** José Sandro Rogério Mendes de Araújo
- **Identificador Persistente (ORCID):** [0009-0009-0909-7391](https://orcid.org/0009-0009-0909-7391)
- **Repositório Canônico:** [github.com/sandromendes/abm-sfc-macro](https://github.com/sandromendes/abm-sfc-macro)
- **Arquivamento e Precedência:** *Concept DOI* `10.5281/zenodo.24846830` e DOI da versão `v0.1.0-alpha` `10.5281/zenodo.24846832` (Zenodo).

### Licenciamento e Condições de Uso

- **Código-Fonte:** Distribuído sob a licença **MIT** (conforme arquivo `LICENSE`). A permissão de uso, cópia, modificação e distribuição—inclusive comercial—fica estritamente condicionada à **preservação integral do aviso de *copyright*** e do texto da licença MIT em todas as cópias ou partes substanciais do software. A licença MIT **não** concede licença implícita ou expressa sobre marcas, nomes institucionais ou direitos morais de autoria.
- **Manuscrito Científico, Diagramas, Matrizes e Documentação (`paper/`, `docs/` e `README.md`):** Disponibilizados sob a licença **Creative Commons Atribuição — Não Comercial 4.0 Internacional (CC BY-NC 4.0)**, salvo indicação expressa em contrário. Qualquer reprodução, tradução, adaptação ou distribuição exige:
  1. **Atribuição integral** ao autor (**José Sandro Rogério Mendes de Araújo**), ao título do trabalho, ao repositório canônico e ao **DOI** correspondente;
  2. **Indicação clara de modificações**, caso o material tenha sido alterado;
  3. **Vedação ao uso comercial** (direto ou indireto) sem autorização prévia e expressa do titular dos direitos autorais.

### Integridade Acadêmica, Precedência e Combate a Cópias Indevidas

- **Direitos Morais e Combate ao Plágio:** Nos termos da legislação autoral aplicável (incluindo a Lei nº 9.610/1998 e a Convenção de Berna), os **direitos morais de autoria** são inalienáveis e irrenunciáveis. É expressamente vedada a omissão do nome do autor, a falsa atribuição de autoria, a remoção de metadados de citação (`CITATION.cff`, cabeçalhos e comentários de autoria) ou a apresentação de trechos conceituais, arquiteturais, textuais ou experimentais deste trabalho como produção própria sem citação acadêmica adequada.
- **Prova de Anterioridade e Rastreabilidade:** A precedência temporal, a integridade das versões e a autoria são auditáveis publicamente por meio do histórico criptográfico de *commits* e *tags* no GitHub, do registro **ORCID** e dos depósitos imutáveis arquivados no **Zenodo** com **DOI**.
- **Limitação de Responsabilidade Científica:** Este ambiente constitui ferramenta de pesquisa e simulação controlada; o autor não se responsabiliza por interpretações econômicas, decisões de política pública ou aplicações operacionais realizadas por terceiros fora das premissas metodológicas e das limitações declaradas em cada versão.