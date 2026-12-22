# Regras dos endpoints · Saldos dos programas (v2)

Contrato em `openapi.yaml`. Aqui está o que cada endpoint faz por dentro, em pseudocódigo neutro. As consultas citadas (3.x, 4.x) estão em `sql/03_consultas_painel.sql` e `sql/04_conferencia.sql`.

Prefixo: `/admin/api/relatorios/saldos-programas`. Todas as respostas em JSON, valores em pontos (número, sem decimais na tela), datas `AAAA-MM-DD` no fuso America/Sao_Paulo.

## 1. Acesso

- Permissão `relatorio_saldos_programas` (Financeiro, Operações, liderança Comercial). Sem ela: `403` e item de menu oculto.
- `/conferencia` exige também a permissão `relatorio_saldos_programas_ti`.
- Somente leitura: nenhum endpoint grava nada.

## 2. Parâmetros comuns

| Parâmetro | Padrão | Regra |
|---|---|---|
| `ate` | hoje | Não pode ser futuro |
| `de` | `ate − 7 dias` | Menor que `ate`; intervalo máximo de 3 anos (`400` acima disso) |
| `escopo` | `ATIVO` | `ATIVO`, `FORA` ou `TODOS` |
| `vertical`, `busca`, `programa_id` | vazio | Vazio = sem filtro. Busca ignora maiúsculas |
| `escopo_dias` | 180 | Configuração do servidor, não vem da tela |

Período anterior (comparativo): `de_ant = de − (ate − de)`, `ate_ant = de`.

## 3. GET /resumo

```
linhas      = consulta 3.1 (de, ate, filtros)
linhas_ant  = consulta 3.1 (de_ant, ate_ant, mesmos filtros)
kpis        = agrega(linhas);  kpis_ant = agrega(linhas_ant)
para cada indicador k: delta_pct[k] = (kpis[k] − kpis_ant[k]) / |kpis_ant[k]|   (null se kpis_ant[k] = 0)
cascata     = consulta 3.2 (de, ate, filtros)
fora        = consulta 3.1 com escopo = FORA  →  { programas: contagem, saldo: Σ saldo_final }
alertas     = seção 9
```

`agrega(linhas)`:

| Campo | Fórmula |
|---|---|
| saldo_final, saldo_inicial, entradas, saidas, lancamentos | Σ da coluna |
| liquido | entradas − saidas (confere: = saldo_final − saldo_inicial; se não bater, registrar erro no log) |
| variacao_pct | (saldo_final − saldo_inicial) / saldo_inicial |
| utilizacao_pct | saidas / entradas (null se entradas = 0) |
| programas | quantidade de linhas |
| programas_com_movimento | linhas com lancamentos > 0 |
| subiram, cairam, compensados, sem_alteracao | contagem por `situacao` |
| concentracao_top5_pct | Σ dos 5 maiores saldo_final / saldo_final total |
| ritmo_diario | Σ ritmo_diario |
| cobertura_dias | saldo_final / ritmo_diario (null se ritmo = 0) |

Cascata na tela, nesta ordem: Saldo inicial → Créditos → Estornos de resgate → Ajustes (+) → Não mapeado (+) → Resgates → Estornos de crédito → Expirações → Ajustes (−) → Não mapeado (−) → Saldo final. Etapa com valor zero aparece com altura mínima e valor 0. Conferência obrigatória: saldo_inicial + Σ cascata = saldo_final.

## 4. GET /serie

```
agrupar padrão: dia se (ate − de) ≤ 31; semana se ≤ 366; mês acima disso
pontos = consulta 3.3 (de, ate, filtros, agrupar)
```

A primeira e a última barra podem ser parciais; o tooltip mostra `inicio – fim`. O mesmo endpoint com `programa_id` alimenta o painel do programa.

## 5. GET /programas

```
linhas = consulta 3.1 (de, ate, filtros)
filtro situacao (opcional) e ordenação no servidor; paginação limite (50, máx. 500) / offset
mini   = consulta 3.4 (ate, ids da página)  →  12 saldos por programa, do mais antigo ao mais recente
```

## 6. GET /programas/{id}

```
programa  = consulta 3.1 (de, ate, escopo = TODOS, programa_id = id)      404 se vazio
cascata  = consulta 3.2 (de, ate, escopo = TODOS, programa_id = id)
serie    = consulta 3.3 (ate − 364, ate, escopo = TODOS, programa_id = id, agrupar = week)
areas    = consulta 3.6 (de, ate, id)
```

## 7. GET /programas/{id}/extrato e GET /movimentacoes

- Extrato: consulta 3.5. Movimentações: consulta 3.7, com `total` = mesma consulta em `COUNT(*)`.
- Ordem: mais recente primeiro. `saldo_depois` = saldo total do programa depois do instante do lançamento.
- Filtros de Movimentações: `tipo`, `conta`, `origem`, `valor_min`, além dos comuns.

## 8. GET /exportar

- `visao` = `programas`, `movimentacoes` ou `extrato` (este com `programa_id`); `formato` = `csv` ou `xlsx`.
- Mesmos filtros da tela, sem paginação (limite de 100 mil linhas; acima disso, `413`).
- Extrato: Data e hora; Tipo; Código; Conta; Área; Valor; Saldo depois; Descrição; Pedido; Destino; Origem; Usuário.
- Texto que começa com `=`, `+`, `-` ou `@` recebe um apóstrofo, para o Excel não executar como fórmula. Vale para CSV e Excel.
- CSV: separador `;`, decimal com vírgula, UTF-8 com BOM. Nome: `saldos-<visao>-AAAAMMDD-AAAAMMDD.<formato>`.
- Colunas de `programas`: Programa; Vertical; Conta principal; Áreas; Saldo final; Saldo inicial; Variação; Variação %; Entradas; Saídas; Créditos; Estornos de resgate; Resgates; Estornos de crédito; Expirações; Ajustes; Não mapeado; Lançamentos; Último movimento; Dias sem movimento; Ritmo diário; Cobertura (dias); Situação; Escopo.
- Colunas de `movimentacoes`: Data e hora; Programa; Tipo; Código; Conta; Área; Valor; Saldo do programa depois; Descrição; Pedido; Destino; Origem; Usuário.

## 9. Alertas (ordem fixa; a tela mostra os 4 primeiros e "Ver todos")

| Ordem | Tipo | Prioridade | Condição | Título | Ação sugerida |
|---|---|---|---|---|---|
| 1 | `DIVERGENCIA` | ALTA | consulta 4.1 com linhas | "N programas com saldo diferente do extrato" | Conferir lançamentos do programa com o TI |
| 2 | `NAO_MAPEADO` | ALTA | consulta 4.2 com linhas | "N códigos de lançamento sem tipo" | Incluir o código em tipo_movimento_mapa |
| 3 | `TRANSFERENCIA_INCOMPLETA` | ALTA | consulta 4.3 com linhas | "N transferências sem os dois lados" | Conferir a transferência com o TI |
| 4 | `ESGOTA_EM_BREVE` | ALTA | escopo ATIVO, saldo_final > 0 e cobertura_dias < 30 | "N programas zeram em até 30 dias" (3 primeiros com dias) | Avisar a conta para recarga |
| 5 | `SALDO_PARADO` | MEDIA | escopo ATIVO, saldo_final > 0 e dias_sem_movimento ≥ 56 | "N programas com saldo parado há 8 semanas ou mais" | Confirmar com a conta se o saldo será usado |
| 6 | `FORA_ESCOPO_COM_SALDO` | MEDIA | escopo FORA com saldo_final > 0 | "N programas fora do escopo com X de saldo" | Confirmar uso ou devolução do saldo |
| 7 | `DESATIVADO_COM_SALDO` | MEDIA | consulta 4.4 com linhas | "N programas desativados com saldo" | Definir destino do saldo |
| 8 | `MAIOR_CONSUMO` | INFO | maior saidas > 0 no período | "Maior consumo: <nome> −N" | Conferir ritmo e recarga prevista |
| 9 | `MAIOR_CREDITO` | INFO | maior creditos > 0 no período | "Maior crédito: <nome> +N" | Conferir com o pedido ou NF |

Os alertas 1, 2, 3 e 7 valem para a base toda, não dependem do filtro da tela.

## 10. Desempenho e cache

- Medido no teste com 500 mil lançamentos e 200 programas: consultas da tela entre 4 e 700 ms (`testes/teste_automatico.py`, parte E).
- Cache de 10 minutos por combinação de parâmetros. A conferência (4.1 a 4.4) roda uma vez por hora e fica em cache para os alertas.
- Índices de `sql/02_indices.sql` obrigatórios.
