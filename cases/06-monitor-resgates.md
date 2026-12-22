# 06 · Monitor de resgates (pedido > voucher > resgate)

**Status:** estudo e especificação; protótipo em SQL com dados fictícios · **Área:** operações / BI · **Meu papel:** desenho do painel, regras e indicadores

## Objetivo
Um pedido feito com pontos passa por etapas até o cliente usar o benefício: pedido, emissão do voucher pelo parceiro e resgate. O objetivo é enxergar cada pedido nessa esteira e ser avisado quando uma etapa não acontece, principalmente do lado do parceiro.

## Proposta
Um painel que acompanha cada pedido pela esteira e mostra onde ele parou.

```mermaid
flowchart LR
    P[Pedido] --> V[Voucher emitido<br/>pelo parceiro]
    V --> R[Resgate concluído]
    P -. falha na emissão .-> E1[Alerta: parceiro]
    V -. sem resgate no prazo .-> E2[Alerta: acompanhamento]
```

## Regras definidas
- O painel mostra **só o número do pedido**, sem dados do cliente.
- O voucher aparece pelo **nome do produto**.
- O resgate conta como **concluído quando o voucher é resgatado**. Uma validação posterior no parceiro não é erro.
- Cada pedido guarda os **pontos usados e o catálogo de origem**, para indicadores futuros.

## Dicionário de indicadores
| KPI | Numerador | Denominador | Janela | Grão |
|---|---|---|---|---|
| Taxa de falha por parceiro | pedidos cujo status final de emissão é falha | pedidos enviados ao parceiro | mês | pedido |
| Tempo até a emissão | minutos entre o pedido e a primeira emissão com sucesso (média e máximo) | — | mês | pedido emitido |
| Taxa de resgate | vouchers resgatados | vouchers emitidos | mês | pedido |
| Emitidos sem resgate | vouchers emitidos e não resgatados após X dias | — | contínua | pedido |
| Volume por catálogo | pedidos | — | mês | pedido |

## Protótipo
O modelo estrela, as consultas SQL e as regras de qualidade de dados estão em [`exemplos/sql`](../exemplos/sql), com base fictícia gerada por script e testes automatizados. O `--salvar base.db` grava a base para abrir no DBeaver ou no Power BI (via conector ODBC do SQLite).

## Stack
SQL (SQLite no protótipo) · modelo estrela · painel de BI · alertas
