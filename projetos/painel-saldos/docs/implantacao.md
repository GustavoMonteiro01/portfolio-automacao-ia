# Implantação no admin

## Ordem

1. **Mapear os tipos de lançamento.** Rodar a consulta de apoio do fim de `sql/01_views_origem.sql` (todos os códigos do extrato) e preencher `tipo_movimento_mapa`. Nenhum código pode ficar de fora.
2. **Views** (`sql/01_views_origem.sql`). Trocar os `<marcadores>` pelas tabelas reais. Os dois lados de uma transferência precisam ter o mesmo `data_hora`.
3. **Índices** (`sql/02_indices.sql`).
4. **Conferência** (`sql/04_conferencia.sql`). 4.1, 4.2, 4.3 e 4.5 precisam voltar vazias; 4.6 precisa bater com o relatório de referência baixado no mesmo momento.
5. **API.** Portar os endpoints de `api/openapi.yaml` para a stack do admin, seguindo `api/regras_endpoint.md` e `api/referencia/servidor.py`.
6. **Tela.** Levar `front/painel-saldos-programas.html` para a rota do admin (estilos com prefixo `sp-`), apontar `window.SALDOS_API` e remover a linha do `mock/demo-api.js`.
7. **Permissões e menu.** `relatorio_saldos_programas` (Financeiro, Operações, liderança Comercial) e `relatorio_saldos_programas_ti` (conferência).
8. **Homologação.** Seguir `docs/homologacao.md`.

## O que ainda depende da base real

- Lista completa dos códigos de lançamento e o tipo de cada um.
- Banco do admin: PostgreSQL ou MySQL 8.
- Conferência do saldo atual contra a soma do extrato. Os testes montam o extrato a partir de leituras semanais; a base real ainda não foi conferida.

## MySQL 8

O SQL foi validado no PostgreSQL 16. No MySQL 8 mudam os pontos abaixo, e a conversão ainda não foi testada:

| PostgreSQL | MySQL 8 |
|---|---|
| `p.ate - 90` (data − inteiro) | `DATE_SUB(p.ate, INTERVAL 90 DAY)` |
| `p.ate - u.ultimo_movimento` (data − data) | `DATEDIFF(p.ate, u.ultimo_movimento)` |
| `generate_series(...)` (3.3 e 3.4) | CTE recursiva (`WITH RECURSIVE baldes AS (...)`) ou tabela calendário |
| `date_trunc('week', d)` | `DATE_SUB(d, INTERVAL WEEKDAY(d) DAY)`; mês: `DATE_FORMAT(d, '%Y-%m-01')` |
| `h.nome \|\| ' ' \|\| h.url` | `CONCAT(h.nome, ' ', h.url)` |
| `CAST(x AS VARCHAR(n))`, `CAST(x AS BIGINT)` | `CAST(x AS CHAR(n))`, `CAST(x AS SIGNED)` |

Funções de janela e CTEs funcionam nos dois.
