# 01 · Auditor de conversas comerciais (IA auditando IA)

**Status:** rotina ativa (tarefa agendada) · **Área:** comercial / IA aplicada · **Meu papel:** idealização, critérios com a liderança comercial e configuração da rotina

## Contexto
O funil comercial tem duas etapas. Primeiro, uma IA de atendimento conversa com o lead que preencheu o formulário. Depois, um executivo assume e agenda a reunião.

## Objetivo
Ler as conversas de forma sistemática e separar, com o trecho como evidência, o que pede ajuste no atendimento automático (resposta, base de conhecimento) do que pede ajuste de processo no time (follow-up, passagem para o executivo).

## O que eu fiz
1. Li uma amostra de conversas e listei os pontos que valia verificar em todas.
2. Levei a proposta à liderança comercial e definimos juntos os critérios: falta de follow-up, demora na passagem para o executivo, no-show, conversa abandonada e encerramento indevido.
3. Desenhei um **agente auditor** com uma base de conhecimento dos produtos e regras, instruído a ser crítico e a citar o trecho da conversa que sustenta cada apontamento.
4. Configurei a execução **agendada duas vezes por semana**, lendo as conversas pelo conector (MCP) da plataforma de atendimento.

```mermaid
flowchart LR
    A[Conversas do período<br/>IA + executivos] --> B[Agente auditor<br/>somente leitura]
    K[(Base de conhecimento<br/>produtos e regras)] --> B
    C[Critérios definidos<br/>com a liderança] --> B
    B --> D{Classificação}
    D -->|Atendimento automático| E[Ajuste de prompt<br/>e da base da IA]
    D -->|Processo do time| F[Follow-up e<br/>passagem]
    B --> G[Relatório por e-mail<br/>para a liderança]
```

## Como o agente analisa cada conversa
| Pergunta | Exemplo de sinal |
|---|---|
| O que o cliente precisava? | Pedido explícito, contexto da empresa, urgência |
| O que foi respondido? | Resposta correta, incompleta ou inconsistente com o catálogo |
| A empresa oferece isso? | Cruzamento com a base de conhecimento |
| Onde a conversa parou? | Sem resposta, sem passagem, no-show |
| O que poderia ter sido feito? | Caminho alternativo que levaria à reunião |

## Resultado
- O relatório separa o que é ajuste no atendimento automático do que é ajuste de processo, sempre com o trecho da conversa como evidência.
- Os apontamentos alimentam ajustes no prompt e na base de conhecimento do atendimento.
- **Ainda não há métrica numérica publicada.** O indicador que proponho acompanhar é a proporção de conversas encerradas indevidamente por semana.
- Junto com o [case 02](02-integracao-leads-webhook-crm.md), fecha o ciclo: um mostra onde a conversa se perde, o outro garante que ela fique registrada no CRM.

## Decisões de desenho e cuidados com dados
- **Somente leitura.** O auditor não responde clientes nem altera dados.
- **Critérios vêm do comercial**, não da IA. O agente aplica a régua, não a inventa.
- **Humano decide.** O relatório sugere, a liderança age.
- **Dados pessoais:** o acesso às conversas é somente leitura e o relatório tem circulação restrita à liderança comercial.

## Stack
LLM com conector MCP · tarefa agendada · base de conhecimento em texto · e-mail
