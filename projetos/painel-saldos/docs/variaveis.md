# Dicionário de variáveis · Painel de Saldos dos Programas

O que a origem precisa entregar e o que o painel calcula.

## 1. Variáveis de origem (o que o dev mapeia)

| View | Campo | Tipo | Obrigatório | Uso no painel |
|---|---|---|---|---|
| vw_programa | programa_id | BIGINT | Sim | Chave |
| vw_programa | nome, vertical, url | VARCHAR | Sim | Tabela, filtros, painel |
| vw_programa | ativo | SMALLINT 0/1 | Sim | Alerta "Desativado com saldo" |
| vw_area | area_id, programa_id, nome | BIGINT, BIGINT, VARCHAR | Sim | Bloco Áreas, extrato |
| vw_saldo_programa_atual | saldo_principal, saldo_areas | NUMERIC(18,2) | Sim | Base de todo saldo histórico |
| vw_saldo_area_atual | programa_id, area_id, saldo | BIGINT, BIGINT, NUMERIC | Sim | Saldo por área |
| vw_extrato_programa | lancamento_id | BIGINT | Sim | Chave, ordem |
| vw_extrato_programa | programa_id | BIGINT | Sim | Agrupamento |
| vw_extrato_programa | data_hora | TIMESTAMP (Brasília) | Sim | Ordem, saldo depois |
| vw_extrato_programa | data_lancamento | DATE | Sim | Períodos, séries |
| vw_extrato_programa | conta | PRINCIPAL / AREAS | Sim | Saldo por conta |
| vw_extrato_programa | area_id | BIGINT | Quando conta = AREAS | Saldo por área |
| vw_extrato_programa | codigo_origem | VARCHAR | Sim | Liga ao mapa de tipos |
| vw_extrato_programa | tipo | 7 tipos + NAO_MAPEADO | Calculado | Cascata, filtros |
| vw_extrato_programa | valor | NUMERIC(18,2) com sinal | Sim | Tudo |
| vw_extrato_programa | descricao | VARCHAR | Não | Extrato |
| vw_extrato_programa | pedido_id | BIGINT | Não | Link para o pedido |
| vw_extrato_programa | destino | VARCHAR | Não | Sankey (fase 2) |
| vw_extrato_programa | origem, usuario | VARCHAR | Não | Rastro de ajustes |

## 2. Variáveis calculadas (o que o painel mostra)

Período = lançamentos com `data_lancamento` depois de `de` até `ate`, inclusive. Saldo numa data = saldo atual − soma dos lançamentos posteriores àquela data.

| Variável | Fórmula | Telas |
|---|---|---|
| saldo_final | saldo atual − Σ valor (data > ate) | Visão geral, Programas, Painel |
| saldo_inicial | saldo atual − Σ valor (data > de) | Cascata, comparativo |
| saldo_principal_final / saldo_areas_final | mesma regra por conta | Painel, CSV |
| entradas | Σ valor > 0, tipo ≠ TRANSFERENCIA, no período | Indicadores, tabela |
| saidas | Σ \|valor < 0\|, tipo ≠ TRANSFERENCIA, no período | Indicadores, tabela |
| liquido | entradas − saidas (= saldo_final − saldo_inicial) | Indicadores |
| por tipo (7 + NAO_MAPEADO) | Σ valor e contagem por tipo no período | Cascata, Movimentações |
| variacao_pct | (saldo_final − saldo_inicial) ÷ saldo_inicial | Indicadores, tabela |
| lancamentos | contagem no período, sem transferências | Indicadores, tabela |
| programas_com_movimento | programas distintos com lançamento no período | Indicadores |
| ultimo_movimento | maior data ≤ ate, tipo ≠ TRANSFERENCIA | Tabela, Fora do escopo |
| dias_sem_movimento | ate − ultimo_movimento | Fora do escopo, alertas |
| escopo | ATIVO (≤ 180 dias), FORA (> 180), NUNCA (sem lançamento; não aparece) | Filtro e aviso |
| situacao | SUBIU, CAIU, COMPENSADO, SEM_ALTERACAO | Tabela |
| ritmo_diario | Σ saídas nos 90 dias até ate ÷ 90 | Tabela, Painel |
| cobertura_dias | saldo_final ÷ ritmo_diario (vazio se ritmo = 0) | Tabela, alerta |
| utilizacao_pct | saidas ÷ entradas no período | Indicadores |
| concentracao_top5 | Σ 5 maiores saldos ÷ saldo total | Indicadores |
| comparativo | mesma variável no período anterior de igual tamanho; Δ% | Indicadores |
| saldo_depois | saldo atual − Σ valor dos lançamentos posteriores ao lançamento | Extrato, linha do tempo |
| divergente | saldo atual ≠ Σ de todo o extrato do programa | Alerta, conferência |

## 3. Fora do escopo

Edição de saldo ou lançamento pela tela, envio automático de e-mail, dados de participantes (pessoas que resgatam), relatórios de outros módulos.
