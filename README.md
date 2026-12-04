```markdown
# `abm-sfc-macro`: Ambiente Macroeconômico Virtual Controlado Híbrido (ABM + SFC + SDE + EINNs + LLMs)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.0000000.svg)](https://doi.org/10.5281/zenodo.0000000)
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

* **Reprodutibilidade Bit a Bit (`SeedSequence` + `PCG64`):** Particionamento hierárquico de sementes por meio do `SubstreamRNGPool`, isolando canais estocásticos (`labor`, `consumption`, `io`, `credit`) e viabilizando pareamento contrafactual sob **Números Aleatórios Comuns (*Common Random Numbers*, CRN)**.
* **Decomposição Telescópica de Impactos:** Controle seletivo de canais (`ChannelLockContext`) e cálculo pareado via `ImpactDecomposer` assegurando o fechamento aditivo exato entre efeito total, direto, indireto (cadeia insumo-produto) e induzido (renda e consumo familiar):

$$\Delta \mathbf{y}_{\text{total}} = \Delta \mathbf{y}_{\text{direto}} + \Delta \mathbf{y}_{\text{indireto}} + \Delta \mathbf{y}_{\text{induzido}}$$


* **Auditabilidade Contábil (`SFCLedger`):** Liquidação obrigatória de cada passo mensal $t_k$ por meio de partidas dobradas entre os cinco setores institucionais, bloqueando qualquer execução cuja discrepância exceda a tolerância $\varepsilon_{\text{SFC}}$.

---

## 3. Estrutura do Repositório

```text
abm-sfc-macro/
├── src/                                  # Código-fonte dos pacotes desacoplados
│   ├── contracts/                        # Esquemas tipados (Pydantic), enums setoriais e contratos de I/O
│   ├── io_utils/                         # Gerenciamento de sementes (PCG64/CRN), Parquet/zstd e DuckDB
│   ├── sfc_core/                         # Motor ABM+SFC, SFCLedger, mercados e ImpactDecomposer
│   ├── scenario_generator/               # Síntese populacional e empresarial inicial (t0)
│   ├── economic_scenario/                # Orquestrador de Monte Carlo, ParamSweep e Seed Variation
│   └── economic_explorer/                # API FastAPI, consultas OLAP DuckDB e painéis analíticos
├── scripts/                              # Pipelines reproduzíveis de experimentos e compilação
│   ├── run_validation_suite.py           # Bateria de verificação estrutural e contábil (SFC/CRN)
│   ├── run_monte_carlo.py                # Execução paralela multi-semente e varredura paramétrica
│   └── compile_paper_tables.py           # Extração via DuckDB para tabelas LaTeX em paper/tables/
├── tests/                                # Suíte automatizada de testes unitários, contábeis e de propriedade
├── paper/                                # Código-fonte modular do artigo científico em LaTeX
│   ├── main.tex                          # Documento mestre orquestrador
│   ├── preamble.tex                      # Pacotes, tipografia, TikZ e configurações de layout
│   ├── macros.tex                        # Notação matemática e identificadores padronizados
│   ├── sections/                         # Seções modulares (00_abstract.tex .. 08_conclusion.tex)
│   ├── figures/                          # Diagramas vetoriais TikZ e figuras arquiteturais
│   ├── tables/                           # Tabelas estruturais e matrizes compiladas por scripts
│   └── 99_references.tex                 # Referências bibliográficas consolidadas
├── data/
│   └── sample/                           # Amostras leves e schemas de referência para validação rápida
├── .gitignore                            # Regras de exclusão para Python, dados pesados e builds LaTeX
├── pyproject.toml                        # Metadados do projeto, dependências e configuração de ferramentas
├── CITATION.cff                          # Metadados formais de citação acadêmica (GitHub / Zenodo)
└── README.md                             # Documentação científica e guia de reprodução

```

---

## 4. Requisitos e Instalação do Ambiente

### 4.1. Requisitos de Sistema

* **Interpretador:** Python `3.11` ou superior (testado em Python `3.11`–`3.14`).
* **Hardware Recomendado:** Processador multi-core para paralelização de réplicas de Monte Carlo; mínimo de 16 GB de RAM (recomendado 32 GB para varreduras extensas de cenários e treinamento local de EINNs).
* **Dependências Opcionais:**
* Aceleração GPU (CUDA) para treinamento de modelos LSTM/TFT em PyTorch;
* Servidor local de inferência (**Ollama** ou **vLLM**) para execução da bateria de estresse de expectativas via agentes LLM;
* Distribuição TeX (TeX Live / MiKTeX) ou editor compatível (TexPage / Overleaf) para compilação do manuscrito em `paper/`.



### 4.2. Instalação Reproduzível

1. **Clonar o repositório:**
```bash
git clone [https://github.com/sandromendes/abm-sfc-macro.git](https://github.com/sandromendes/abm-sfc-macro.git)
cd abm-sfc-macro

```


2. **Criar e ativar um ambiente virtual isolado:**
* **Linux / macOS / Git Bash:**
```bash
python -m venv .venv
source .venv/bin/activate

```


* **Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

```




3. **Instalar o pacote em modo editável e suas dependências:**
```bash
python -m pip install --upgrade pip
pip install -e ".[dev]"

```


*(Caso utilize arquivo `requirements.txt`, execute `pip install -r requirements.txt`.)*

---

## 5. Protocolo de Execução e Reprodução dos Experimentos

Todas as execuções são parametrizadas por sementes determinísticas (`--seed`), garantindo que qualquer trajetória ou tabela possa ser integralmente reproduzida.

### Etapa 1: Verificação da Integridade Contábil e Testes Automatizados

Antes de iniciar simulações em escala completa, valide o fechamento de soma zero do `SFCLedger`, o isolamento de subfluxos `PCG64` e a exatidão da decomposição telescópica:

```bash
pytest -v

```

### Etapa 2: Geração Determinística do Estado Inicial ($t_0$)

Sintetiza a população inicial de famílias (`HOUSEHOLDS`), firmas (`FIRMS`) e regras fiscais (`GOVERNMENT`), persistindo `agents_t0.parquet` e `config.json`:

```bash
python -m scenario_generator.cli \
  --seed 42 \
  --n-households 10000 \
  --n-firms 1000 \
  --output-dir results/baseline_t0

```

### Etapa 3: Simulação Individual e Decomposição Telescópica (CRN)

Executa o laço mensal ($t_1 \to t_N$) em memória e compara cenários contrafactuais pareados sob Números Aleatórios Comuns para isolar impactos diretos, indiretos e induzidos:

```bash
python -m economic_scenario.cli run-impact \
  --t0-dir results/baseline_t0 \
  --horizon 60 \
  --seed 42 \
  --shock-type minimum_wage_adjustment \
  --shock-magnitude 0.05 \
  --output-dir results/exp_impact_mw

```

### Etapa 4: Bateria de Monte Carlo Multi-Semente e Varredura Paramétrica

Executa múltiplas réplicas independentes ou pareadas em paralelo, gravando atomicamente `metadata.json`, `metrics.parquet` e `snapshots.parquet`:

```bash
python -m economic_scenario.cli run-montecarlo \
  --t0-dir results/baseline_t0 \
  --horizon 60 \
  --n-seeds 30 \
  --base-seed 1000 \
  --workers 8 \
  --output-dir results/exp_mc_30seeds

```

### Etapa 5: Consulta Analítica OLAP (DuckDB) e Exploração Interativa

* **Compilação automática de tabelas LaTeX para o artigo:**
```bash
python scripts/compile_paper_tables.py \
  --experiment-dir results/exp_mc_30seeds \
  --output-tex paper/tables/tab_results_matrix.tex

```


* **Inicialização da API analítica (`economic-explorer`):**
```bash
uvicorn economic_explorer.api:app --host 127.0.0.1 --port 8000

```


Endpoints principais:
* `GET /api/v1/analytics` — Séries temporais agregadas e indicadores macroeconômicos;
* `GET /api/v1/impact-analysis` — Decomposição telescópica (direto, indireto e induzido);
* `GET /api/v1/monte-carlo` — Bandas quantílicas ($P_{10}$, $P_{50}$ e $P_{90}$) e métricas de risco de cauda;
* `GET /api/v1/sfc-balance` — Auditoria contábil intersetorial e verificação de violações SFC.



---

## 6. Compilação do Manuscrito Científico (`paper/`)

O manuscrito em LaTeX está organizado de forma modular em `paper/` para facilitar o controle de versão e a atualização automatizada de tabelas e figuras:

```bash
cd paper
pdflatex -interaction=nonstopmode main.tex
pdflatex -interaction=nonstopmode main.tex

```

*(Alternativamente, os arquivos de `paper/` podem ser carregados diretamente no **TexPage** ou **Overleaf**, definindo `main.tex` como documento principal).*

---

## 7. Reprodutibilidade Científica e Princípios FAIR

Este projeto segue rigorosamente os princípios **FAIR** (*Findable, Accessible, Interoperable, Reusable*) para software e dados de pesquisa:

* **Rastreabilidade de Metadados:** Cada diretório de saída em `results/<experiment_id>/` registra em `metadata.json` a versão do código (*commit hash*), a semente mestra (`master_seed`), os subfluxos `PCG64`, a tolerância numérica $\varepsilon_{\text{SFC}}$, o número de violações contábeis (`sfc_violations_count`) e os parâmetros completos do cenário.
* **Formato Aberto e Interoperável:** Os artefatos tabulares são persistidos em **Apache Parquet** com compressão `zstd` e tipagem estrita, permitindo leitura imediata em Python, R, Julia ou SQL via **DuckDB**.
* **Arquivamento Imutável (GitHub + Zenodo):** Cada marco experimental ou versão submetida do artigo é publicada como uma *Release* versionada no GitHub e arquivada automaticamente no **Zenodo** com emissão de Identificador de Objeto Digital (DOI) persistente.

---

## 8. Como Citar Este Trabalho

Caso utilize este código, a arquitetura metodológica ou os artefatos experimentais em sua pesquisa, cite o repositório/software e o manuscrito associado:

### BibTeX

```bibtex
@software{araujo2026abmsfc,
  author       = {de Araújo, José Sandro Rogério Mendes},
  title        = {{abm-sfc-macro: Ambiente Macroeconômico Virtual Controlado Híbrido Integrando ABM, Contabilidade Stock-Flow Consistent, SDEs, EINNs e Agentes Baseados em LLMs}},
  year         = {2026},
  publisher    = {Zenodo},
  version      = {v0.1.0},
  doi          = {10.5281/zenodo.0000000},
  url          = {[https://doi.org/10.5281/zenodo.0000000](https://doi.org/10.5281/zenodo.0000000)}
}

```

> **Nota sobre Identificadores:** Atualize o número do DOI (`10.5281/zenodo.0000000`) neste `README.md`, no arquivo `CITATION.cff` e no cabeçalho de `paper/main.tex` assim que publicar a primeira *Release* oficial integrada ao Zenodo.

---

## 9. Autor e Governança

* **Autor:** José Sandro Rogério Mendes de Araújo
* **ORCID:** [0009-0009-0909-7391](https://www.google.com/url?sa=E&source=gmail&q=https://orcid.org/0009-0009-0909-7391)
* **Repositório Oficial:** [github.com/sandromendes/abm-sfc-macro](https://www.google.com/search?q=https://github.com/sandromendes/abm-sfc-macro)

### Licença e Governança de Ciência Aberta

* O **código-fonte** deste repositório é distribuído sob os termos da licença **MIT** (ou Apache 2.0, conforme arquivo `LICENSE`).
* O **manuscrito científico, diagramas e documentação** em `paper/` são disponibilizados sob a licença **Creative Commons Attribution 4.0 International (CC BY 4.0)**, permitindo reutilização e adaptação mediante atribuição explícita ao autor e ao DOI correspondente.

```

