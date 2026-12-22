# 07 · Classificação de tickets por severidade (SEV1 a SEV4)

**Status:** em implantação · **Área:** processos / operações · **Meu papel:** proposta, régua de severidade e treinamento

## Objetivo
Concentrar todos os pedidos internos num só canal, com prioridade clara e medida, para que o time saiba o que atender primeiro e quanto tempo cada nível leva.

## O que eu fiz
1. Propus **centralizar todas as demandas em tickets** e liberar a abertura para todos os colaboradores, com treinamento.
2. Criei a **régua de severidade** usada no formulário de abertura:

| Nível | Critério | Exemplo |
|---|---|---|
| SEV1 | Para a operação ou afeta muitos clientes | Sistema de pedidos indisponível |
| SEV2 | Afeta um cliente ou processo importante, sem contorno | Pedido de cliente corporativo travado |
| SEV3 | Problema com contorno disponível | Relatório com campo errado |
| SEV4 | Melhoria ou dúvida | Sugestão de nova tela |

3. Levantei os requisitos da próxima etapa, desenvolvida pelo time de tecnologia: **triagem por IA**, que lê o ticket e sugere severidade e complexidade, e um alerta imediato para SEV1.

## Indicadores para acompanhar
| Indicador | Definição | Recorte |
|---|---|---|
| Volume | tickets abertos | por severidade e por área, semanal |
| Tempo até a primeira resposta | abertura → primeira resposta, p50 e p90 | por severidade |
| Tempo de resolução | abertura → encerramento, p50 e p90 | por severidade |
| Reclassificação | tickets cuja severidade mudou ÷ tickets | mensal, mede a clareza da régua |

## Stack
Ferramenta de tickets · formulário padronizado · documentação de treinamento · IA para triagem (próxima fase)
