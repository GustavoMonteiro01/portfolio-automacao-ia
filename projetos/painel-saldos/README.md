# Painel de Saldos dos Programas

Tela de BI para acompanhar o saldo de cada programa em qualquer data, tudo o que entrou e saiu no período e a comparação com o período anterior. Inclui o modelo de dados em SQL (PostgreSQL), a API com contrato OpenAPI, a tela e os testes.

**Status:** projeto em andamento. É a referência para o time de desenvolvimento, ainda não ligada a uma base real.

**Como foi feito:** as regras, os casos de borda e as decisões são do projeto que eu conduzo; o código foi escrito em par com IA, e eu reviso e decido o que entra. Os dados são simulados e os nomes, inventados.

![Visão geral do painel com dados simulados](docs/img/visao-geral.png)

> Todos os dados deste repositório são simulados. Não inclua nomes ou saldos de clientes: veja [dados/exemplo](dados/exemplo/README.md).

## Ver funcionando

**Só a tela:** baixe o repositório e abra `projetos/painel-saldos/front/painel-saldos-programas.html` no navegador.

**Tela + API + banco**, com Docker, nesta pasta:

```bash
docker compose up --build
```

Abra <http://localhost:8090>. A data está fixada em 23/11/2026, quando terminam os dados de exemplo.

**Sem Docker**, com Python 3.10 ou mais novo e um PostgreSQL 16 de teste:

```bash
pip install -r requirements-dev.txt
export PGHOST=localhost PGDATABASE=saldos PGUSER=postgres PGPASSWORD=...
python3 testes/teste_automatico.py     # apaga e recria os schemas teste e teste_perf
python3 testes/teste_api.py
HOJE=2026-11-23 python3 api/referencia/servidor.py
```

## Como funciona

```mermaid
flowchart LR
  T[(Tabelas do admin)] --> V[5 views +<br>tipo_movimento_mapa]
  V --> Q[Consultas SQL]
  Q --> A[API de leitura]
  A --> P[Tela]
```

- **Sem foto diária nem rotina agendada.** Saldo numa data = saldo atual − lançamentos posteriores a ela.
- **Cada código de lançamento vira um tipo:** crédito, estorno de resgate, resgate, estorno de crédito, expiração, ajuste ou transferência. Código sem tipo aparece como "Não mapeado", entra nos totais e gera alerta.
- **Transferência** entre conta principal e áreas aparece no extrato, mas não conta como entrada nem saída.
- **Escopo:** a visão principal mostra programas com movimento nos últimos 180 dias. Os demais ficam em "Fora do escopo".

<details><summary>Mais telas</summary>

![Aba Programas](docs/img/programas.png)
![Painel de um programa](docs/img/painel-programa.png)

</details>

## Estrutura

| Caminho | O que é |
|---|---|
| `sql/01_views_origem.sql` | Mapa de tipos e views. **Único SQL de consulta a adaptar** às tabelas reais |
| `sql/02_indices.sql` | Índices da tabela de extrato (trocar os nomes) |
| `sql/03_consultas_painel.sql` | As 8 consultas da tela |
| `sql/04_conferencia.sql` | Conferências de consistência |
| `api/openapi.yaml` | Contrato dos 9 endpoints |
| `api/regras_endpoint.md` | Regras de cada endpoint, indicadores e alertas |
| `api/referencia/servidor.py` | API de referência em Python, para portar |
| `front/` | Tela em HTML, CSS e JavaScript com Apache ECharts |
| `testes/` | Testes do SQL e da API |
| `docs/implantacao.md` | Passo a passo para levar ao admin e diferenças do MySQL 8 |
| `docs/homologacao.md` | Roteiro com Financeiro e Operações |
| `docs/variaveis.md` | Variáveis de origem e calculadas |

## Situação

A API de referência **não tem login** e não deve ir para produção. O que falta está em [docs/implantacao.md](docs/implantacao.md#o-que-ainda-depende-da-base-real).

## Licença

Mesma licença do repositório (MIT). O Apache ECharts, em `front/vendor`, segue a licença Apache 2.0 (`front/vendor/ECHARTS_LICENSE.txt`).
