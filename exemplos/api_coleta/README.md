# Coleta de API REST e armazenamento de documentos JSON (estudo)

Exemplo de estudo, não é um case: cobre o lado "puxar dados de uma API" e o modelo de banco de documentos, que completam o [case 02](../../cases/02-integracao-leads-webhook-crm.md) (lá o dado chega por webhook).

```bash
python -m exemplos.api_coleta.demo
```

Sobe uma API local e simulada com 3 páginas de pedidos, em que a primeira página falha uma vez com 503. A saída mostra a nova tentativa, a coleta das 3 páginas e consultas sobre os documentos guardados.

```mermaid
flowchart LR
    A[API REST paginada] -->|GET + JSON| C[cliente.py<br/>retry, paginação]
    C -->|documento como veio| D[(armazem.py<br/>coleção + id + JSON)]
    D --> Q[Consultas por campo<br/>e agrupamentos]
```

## Cliente (`cliente.py`)
| Situação | Comportamento |
|---|---|
| 429, 500, 502, 503, 504, servidor fora do ar, conexão cortada no meio da resposta | Nova tentativa com espera exponencial (0,5 s, 1 s, 2 s...), com teto de 30 s |
| Cabeçalho `Retry-After` em segundos | Usa o tempo pedido pela API (outro formato cai na espera exponencial) |
| 400, 401, 404 | Falha na hora: repetir não resolve |
| Resposta que não é JSON | `ErroDeApi` |
| Paginação pelo campo `proxima` | Segue até o fim, só no mesmo servidor, com limite de páginas e detecção de laço |
| URL que não é http ou https (ex.: `file://`) | Recusada |
| Redirecionamento (301, 302...) | Seguido só no mesmo servidor e esquema; para outro servidor, ou de https para http, recusado |

## Armazém de documentos (`armazem.py`)
Guarda cada registro como veio da API (coleção + id + documento JSON), sem quebrar em colunas na entrada. Assim um campo novo na API não quebra a carga, e a modelagem em tabelas acontece depois, na camada de análise ([mini-BI em SQL](../sql)).

Roda em SQLite com as funções JSON para não depender de servidor. O desenho é o mesmo de um banco de documentos como o MongoDB:

| Operação | Aqui | MongoDB |
|---|---|---|
| Gravar sem duplicar | `INSERT ... ON CONFLICT DO UPDATE` | `replace_one(filtro, doc, upsert=True)` |
| Filtrar por campo | `json_extract(corpo, '$.status') = ?` | `find({"status": "falha"})` |
| Agrupar | `GROUP BY json_extract(...)` | `aggregate([{"$group": ...}])` |

Cuidados: o nome do campo é validado antes de virar caminho JSON (evita injeção), o banco recusa corpo que não é JSON válido (`CHECK (json_valid(corpo))`) e gravar o mesmo id de novo substitui em vez de duplicar.

## Testes
`tests/test_api_coleta.py` sobe a API falsa numa porta local e testa as respostas de verdade por HTTP: novas tentativas, `Retry-After`, erros definitivos, servidor fora do ar, conexão cortada, paginação, laço, upsert e consultas.

## Próximo passo
Trocar o SQLite por um MongoDB real (local ou Atlas gratuito) mantendo a mesma interface do `ArmazemDeDocumentos`.
