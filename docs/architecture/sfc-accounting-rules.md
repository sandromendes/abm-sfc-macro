# Especificação de Regras Contábeis Stock-Flow Consistent (`sfc-accounting-rules.md`)

**Caminho Canônico:** `docs/architecture/sfc-accounting-rules.md`

**Pacote de Referência:** `libs/sfc-core`

**Setores Institucionais Canônicos:** `HOUSEHOLDS`, `FIRMS`, `GOVERNMENT`, `BANK`, `EXTERNAL`

---

## 1. Princípio Fundamental e Invariante de Fechamento

Todo movimento financeiro ou fluxo de recursos contabilizado na simulação deve obedecer ao fechamento de soma zero entre os cinco setores institucionais:

$$\left\vert{} \sum_{s \in \mathcal{S}} \Phi_{s,t} \right\vert{} \le 10^{-8}, \qquad \mathcal{S} = \{\text{HOUSEHOLDS}, \text{FIRMS}, \text{GOVERNMENT}, \text{BANK}, \text{EXTERNAL}\}$$

onde $\Phi_{s,t}$ representa o fluxo financeiro líquido do setor $s$ no passo temporal $t$.

### Regra de Lançamento em Pares

1. **Simetria de Origem e Destino:** Toda transferência financeira de valor $v \ge 0$ entre um setor pagador (origem, sinal negativo $-v$) e um setor recebedor (destino, sinal positivo $+v$) deve ser registrada como par complementar antes da consolidação do período.
2. **Transferências Multipartidas:** Quando uma operação envolve mais de dois setores (por exemplo, consumo tributado com parcela para firma e parcela para governo), a soma algébrica de todas as pernas da operação deve ser identicamente nula dentro da tolerância numérica.
3. **Proibição de Lançamento Órfão:** É vedado registrar entrada de caixa ou crédito em um setor sem a contrapartida correspondente no setor de origem ou na conta de intermediação/compensação definida.

---

## 2. Consistência entre Fluxos e Estoques

A contabilidade SFC exige coerência rigorosa entre fluxos periódicos e saldos de balanço ao final de cada passo $t$:

$$\mathbf{E}_{s,a,t} = \mathbf{E}_{s,a,t-1} + \Delta \mathbf{F}_{s,a,t} + \Delta \mathbf{V}_{s,a,t}$$

* **Fluxos de caixa/liquidez ($\Delta \mathbf{F}$):** Alteram saldos monetários/depósitos e posições de liquidez conforme entradas e saídas efetivamente liquidadas.
* **Estoques reais e financeiros ($\mathbf{E}$):** Estoques físicos de bens/insumos, empréstimos, depósitos e obrigações fiscais devem refletir os fluxos realizados no período sem criação ou destruição artificial de moeda.
* **Reavaliações explícitas ($\Delta \mathbf{V}$):** Ajustes de valor de mercado ou reavaliações explícitas devem ser separados de transferências financeiras líquidas para não distorcer a soma zero dos fluxos monetários.

---

## 3. Desequilíbrios Reais Sem Quebra Contábil

O modelo opera com fricções reais e desequilíbrios de curto prazo (excesso de oferta, racionamento de crédito, desemprego, variação de informalidade ou gargalos de insumos). Esses fenômenos devem ser absorvidos por variáveis reais, estoques ou preços — nunca por resíduos contábeis:

* **Excesso de oferta / vendas abaixo da produção:** A parcela não vendida permanece como estoque físico no setor produtivo; apenas os pagamentos efetivamente realizados geram fluxos financeiros.
* **Racionamento de crédito ou restrição de liquidez:** Operações não concedidas ou não liquidadas não geram fluxo financeiro; apenas créditos efetivamente desembolsados ou pagos entram nos pares de débito e crédito.
* **Economia fechada vs. aberta:** Quando não há transações com o resto do mundo no cenário, o fluxo líquido de `EXTERNAL` no período deve ser `0.0`.

---

## 4. Integridade Numérica, Tolerância e Auditoria

* **Tolerância de Soma Zero:** O resíduo absoluto consolidado no passo $t$ deve satisfazer `abs(sum_flows_t) <= 1e-8` (respeitando limites mais estritos quando configurados na auditoria do motor).
* **Prevenção de Erro de Ponto Flutuante:** Evite arredondamentos independentes sem fechamento de resíduo ou operações com valores `NaN`/`inf`; qualquer violação deve ser registrada no log/relatório de auditoria SFC e invalidar a conformidade contábil do passo.
* **Auditoria por Passo e por Experimento:** Cada execução deve consolidar o maior desvio absoluto observado (`sfc_max_abs_imbalance`) e o total de violações (`sfc_violations_count`) para rastreabilidade em `metadata.json` e `metrics.parquet`.

---

## 5. Exemplos Práticos de Lançamento

### Exemplo A — Pagamento de Salários (`FIRMS` $\to$ `HOUSEHOLDS`)

Pagamento de `1000.0` em salários:

* `FIRMS`: `-1000.0`
* `HOUSEHOLDS`: `+1000.0`
* `GOVERNMENT`: `0.0`
* `BANK`: `0.0`
* `EXTERNAL`: `0.0`
* **Soma:** `0.0` (`|0.0| <= 1e-8`).

### Exemplo B — Consumo com Tributo Indireto (`HOUSEHOLDS` $\to$ `FIRMS` e `GOVERNMENT`)

Consumo total de `550.0`, sendo `500.0` retidos pela firma e `50.0` recolhidos em tributos indiretos:

* `HOUSEHOLDS`: `-550.0`
* `FIRMS`: `+500.0`
* `GOVERNMENT`: `+50.0`
* `BANK`: `0.0`
* `EXTERNAL`: `0.0`
* **Soma:** `0.0` (`|0.0| <= 1e-8`).

### Exemplo C — Empréstimo Bancário (`BANK` $\to$ `FIRMS`)

Concessão de `200.0` de crédito:

* Fluxo de liquidez no período: `BANK` `-200.0`, `FIRMS` `+200.0` (soma `0.0`).
* Balanço patrimonial: passivo de empréstimo da firma aumenta em `+200.0` e ativo de empréstimo do banco aumenta em `+200.0` (com a contrapartida de caixa/reservas coerente).