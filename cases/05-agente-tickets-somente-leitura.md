# 05 · Agente de análise de tickets (somente leitura)

**Status:** em desenho, ainda não implementado · **Área:** operações / IA aplicada · **Meu papel:** idealização e especificação, a construir junto com o time de tecnologia

## Objetivo
O atendimento abre tickets para Operações sobre cupons, pedidos e pedidos de marketplace, e cada um pede uma consulta aos sistemas antes da resposta. O objetivo é entregar essa consulta pronta para a pessoa de Operações decidir mais rápido.

## Proposta
Um agente de IA acionado por Operações dentro da ferramenta de tickets que:
1. lê o ticket e identifica o tipo (cupom, pedido, marketplace);
2. consulta a base **apenas para leitura**;
3. devolve um **parecer** com a causa provável, as evidências consultadas e uma sugestão de resposta;
4. **não executa nada**: quem decide e responde é sempre a pessoa de Operações.

```mermaid
sequenceDiagram
    participant Op as Operações
    participant Ag as Agente (leitura)
    participant DB as Base (réplica, só leitura)
    Op->>Ag: Analisar ticket 123
    Ag->>DB: Consulta pedido / cupom
    DB-->>Ag: Dados com campos pessoais mascarados
    Ag-->>Op: Causa provável + evidências + sugestão
    Op->>Op: Decide e responde ao atendimento
```

## Guarda-corpos previstos
| Risco | Controle |
|---|---|
| Alterar dados por engano | Usuário de banco só com leitura |
| Expor dado pessoal | Campos pessoais mascarados na consulta |
| Resposta sem base | Parecer sempre cita as evidências consultadas |
| Falta de rastreio | Toda consulta e todo parecer ficam registrados |
| Automação sem supervisão | Nenhuma ação sem decisão humana |

## Como vou medir
Começar por um tipo de ticket (cupom) e comparar o tempo até a primeira resposta antes e depois, por severidade (ver [case 07](07-severidade-tickets.md)).

## Stack prevista
LLM · conector de banco somente leitura · ferramenta de tickets · log de auditoria
