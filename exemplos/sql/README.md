# Mini-BI do monitor de resgates (SQL)

Exemplo do [case 06](../../cases/06-monitor-resgates.md) e da regra de status final do [case 04](../../cases/04-conciliacao-parceiros.md), em **SQLite** (já vem com o Python). Os dados são **100% fictícios** e saem de um gerador com semente fixa, então rodar duas vezes dá o mesmo resultado.

```bash
python -m exemplos.sql.kpis                  # imprime os KPIs
python -m exemplos.sql.kpis --salvar base.db # grava a base (substitui se já existir) para abrir no DBeaver ou no Power BI via ODBC
```

![Painel do monitor de resgates com dados fictícios](painel.svg)

O painel é gerado das mesmas consultas por [`painel.py`](painel.py) (`make painel`). Um teste acusa se a imagem publicada ficar diferente do que o código gera.

## Modelo de dados

```mermaid
erDiagram
    dim_parceiro ||--o{ fato_pedido : fornece
    dim_catalogo ||--o{ fato_pedido : origina
    fato_pedido ||--|{ fato_tentativa_emissao : tem
    fato_pedido ||--o| fato_resgate : vira
    dim_parceiro { int parceiro_id PK
                   text nome }
    dim_catalogo { int catalogo_id PK
                   text nome
                   text segmento }
    fato_pedido { int pedido_id PK
                  int catalogo_id FK
                  int parceiro_id FK
                  text pedido_em
                  int pontos }
    fato_tentativa_emissao { int tentativa_id PK
                             int pedido_id FK
                             text tentativa_em
                             text status }
    fato_resgate { int pedido_id PK
                   text resgatado_em }
```

| Tabela | Grão (uma linha por…) |
|---|---|
| `dim_parceiro` | parceiro fornecedor de vouchers |
| `dim_catalogo` | catálogo de cliente |
| `fato_pedido` | pedido feito com pontos |
| `fato_tentativa_emissao` | **tentativa** de emitir o voucher (pode haver várias por pedido) |
| `fato_resgate` | voucher resgatado |

## Dicionário de KPIs

| KPI | Numerador | Denominador | Grão | Consulta |
|---|---|---|---|---|
| Taxa de falha real por parceiro | pedidos cujo status final é falha | pedidos enviados ao parceiro | pedido | `kpi_falha_por_parceiro.sql` |
| Taxa de falha "por linha" (errada) | tentativas com falha | tentativas | tentativa | `kpi_falha_por_parceiro.sql` |
| Tempo até a emissão | minutos entre o pedido e a primeira tentativa com sucesso (média e máximo) | — | pedido emitido | `tempo_emissao.sql` |
| Taxa de resgate | vouchers resgatados | vouchers emitidos | pedido | `funil_resgate.sql` |
| Qualidade de dados | registros que violam cada regra | — | regra | `qualidade_dados.sql` |

A coluna "taxa por linha" existe de propósito: ela mostra quanto a métrica infla quando se conta tentativa em vez de pedido.

## Técnicas usadas
- `ROW_NUMBER() OVER (PARTITION BY … ORDER BY …)` para pegar o status final, com desempate determinístico.
- CTEs (`WITH`) para separar as etapas da consulta.
- `LEFT JOIN` + `NULLIF` para o funil sem divisão por zero.
- Regras de qualidade como consulta que devolve violações; o script sai com código 1 se alguma for maior que zero.
- Teste que confere se o SQL e o Python (`exemplos/conciliacao`) chegam ao mesmo status final.
