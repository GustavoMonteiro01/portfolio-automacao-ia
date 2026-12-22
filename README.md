# Portfólio · Dados, Automação e IA aplicada a operações

![testes](https://github.com/GustavoMonteiro01/portfolio-automacao-ia/actions/workflows/testes.yml/badge.svg)

Projetos que conduzi entre **operações, comercial e tecnologia**: conciliação e qualidade de dados, integração por webhook e API, auditorias automáticas e agentes de IA.

Todo case traz objetivo, status e meu papel; os entregues também mostram o que fiz e o resultado; os em andamento, a proposta (ou o que já foi feito) e os indicadores que vão medir o resultado. Onde faz sentido, há um exemplo executável em Python ou SQL, com testes.

## Comece por aqui (5 minutos)
1. [Case 04 · Conciliação](cases/04-conciliacao-parceiros.md): por que o grão da tabela muda a taxa de falha, com a regra em Python e em SQL.
2. [Mini-BI em SQL](exemplos/sql): modelo estrela, KPIs com fórmula e regras de qualidade de dados.
3. [Case 02 · Webhook → CRM](cases/02-integracao-leads-webhook-crm.md): a regra de criar ou atualizar em uso e, no exemplo, assinatura HMAC, idempotência e eventos fora de ordem.
4. [Coleta de API + documentos JSON](exemplos/api_coleta): retry com `Retry-After`, paginação e o modelo de banco de documentos (estudo).

## Entregues e em uso

| # | Case | Competência de dados | Status | Código |
|---|---|---|---|---|
| 04 | [Conciliação com parceiros](cases/04-conciliacao-parceiros.md) | grão, chave de cruzamento, status final | Rotina mensal | [Python](exemplos/conciliacao) · [SQL](exemplos/sql) |
| 03 | [Controle preventivo de margem](cases/03-auditoria-markup.md) | regra de qualidade com quarentena, `Decimal` | Rotina diária | [auditoria_markup](exemplos/auditoria_markup) |
| 02 | [Integração de leads por webhook com o CRM](cases/02-integracao-leads-webhook-crm.md) | chave natural, upsert | Em uso (especificado por mim, implementado pelo time de desenvolvimento) | [webhook_crm](exemplos/webhook_crm) (amplia a regra) |
| 01 | [Auditor de conversas comerciais](cases/01-auditor-conversas-comerciais.md) | critérios de negócio aplicados por IA | Rotina agendada | — |

## Em andamento

| # | Case | Competência de dados | Status | Código |
|---|---|---|---|---|
| 06 | [Monitor de resgates](cases/06-monitor-resgates.md) | modelo estrela, dicionário de KPIs | Especificação + protótipo fictício | [SQL](exemplos/sql) |
| 07 | [Severidade de tickets SEV1 a SEV4](cases/07-severidade-tickets.md) | indicadores p50/p90 por severidade | Em implantação | — |
| 05 | [Agente de tickets somente leitura](cases/05-agente-tickets-somente-leitura.md) | governança de dados em IA | Em desenho | — |

## Painel do mini-BI (dados fictícios)
![Painel do monitor de resgates com dados fictícios](exemplos/sql/painel.svg)

Gerado das consultas em [`exemplos/sql`](exemplos/sql). O gráfico da esquerda mostra a decisão do case 04: contar tentativas em vez de pedidos infla a taxa de falha.

## Estudos
| Estudo | Competência | Código |
|---|---|---|
| Coleta de API REST paginada e armazém de documentos JSON | HTTP, retry, paginação, modelo NoSQL | [api_coleta](exemplos/api_coleta) |

## Como este portfólio foi feito
- Os cases descrevem trabalho real. Nomes de empresas, clientes, sistemas e pessoas foram removidos, e **todos os números dos exemplos são fictícios**.
- Os exemplos de código são **versões didáticas escritas em par com o Claude Code**: as regras de negócio e os casos de borda vêm dos projetos reais; eu reviso e decido o que entra, e cada exemplo roda no CI a cada mudança.
- Meu Python ainda é básico e está em evolução (pytest, Git no dia a dia, NoSQL); meu forte é SQL, planilhas, especificação e automação.

## Princípios
- Começo pelo **problema de negócio**, não pela ferramenta.
- **Dado tratado antes de analisado:** grão declarado, chave única, status final, estrutura padronizada.
- **IA com guarda-corpos:** acesso mínimo (leitura quando possível), decisão final humana e registro do que foi feito.
- **Especificação clara para o desenvolvimento:** fluxo, campos, regras e casos de borda.

## Rodando
Requer Python 3.10 ou mais recente. Os exemplos usam só a biblioteca padrão (inclusive o SQLite); pytest e ruff são dependências de desenvolvimento.

```bash
git clone https://github.com/GustavoMonteiro01/portfolio-automacao-ia.git
cd portfolio-automacao-ia
python -m pip install -e ".[dev]"
make teste       # testes com cobertura mínima de 90%
make kpis        # KPIs do mini-BI em SQL
make auditoria   # auditoria de markup no CSV de exemplo (sai com código 1: há 3 problemas plantados)
make coleta      # coleta de uma API local e fictícia, com retry e armazém de documentos
```

O CI roda lint (ruff), formatação e testes em Python 3.10 a 3.13.

## Estrutura
```
cases/                      um arquivo por case
exemplos/conciliacao/       status final, taxa real × taxa por linha, conciliação por chave e valor
exemplos/sql/               modelo estrela em SQLite, consultas de KPI e de qualidade de dados
exemplos/webhook_crm/       upsert idempotente, HMAC, eventos fora de ordem, log mascarado
exemplos/auditoria_markup/  cálculo e classificação de markup, CSV no formato do Excel brasileiro
exemplos/api_coleta/        cliente HTTP com retry e paginação, armazém de documentos JSON
tests/                      testes pytest (parametrize, fixtures)
```

## Próximos passos
- Webhook com FastAPI e persistência com chave única (hoje a idempotência do exemplo é em memória).
- Trocar o SQLite do armazém de documentos por um MongoDB real, com a mesma interface.
- Painel no Power BI sobre a base do mini-BI.

## Contato
**Gustavo Monteiro** · Dados, Automação e IA · São Paulo, SP · [github.com/GustavoMonteiro01](https://github.com/GustavoMonteiro01)
