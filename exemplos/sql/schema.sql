-- Modelo estrela do monitor de resgates (dados fictícios).
-- Grão de cada tabela documentado ao lado do nome.

CREATE TABLE dim_parceiro (          -- uma linha por parceiro fornecedor de vouchers
    parceiro_id   INTEGER PRIMARY KEY,
    nome          TEXT NOT NULL UNIQUE
);

CREATE TABLE dim_catalogo (          -- uma linha por catálogo de cliente
    catalogo_id   INTEGER PRIMARY KEY,
    nome          TEXT NOT NULL UNIQUE,
    segmento      TEXT NOT NULL
);

CREATE TABLE fato_pedido (           -- uma linha por pedido feito com pontos
    pedido_id     INTEGER PRIMARY KEY,
    catalogo_id   INTEGER NOT NULL REFERENCES dim_catalogo (catalogo_id),
    parceiro_id   INTEGER NOT NULL REFERENCES dim_parceiro (parceiro_id),
    pedido_em     TEXT    NOT NULL,  -- ISO 8601
    pontos        INTEGER NOT NULL CHECK (pontos > 0)
);

CREATE TABLE fato_tentativa_emissao ( -- uma linha por TENTATIVA de emitir o voucher (há retentativas)
    tentativa_id  INTEGER PRIMARY KEY,
    pedido_id     INTEGER NOT NULL REFERENCES fato_pedido (pedido_id),
    tentativa_em  TEXT    NOT NULL,
    status        TEXT    NOT NULL CHECK (status IN ('sucesso', 'falha'))
);

CREATE TABLE fato_resgate (          -- uma linha por voucher resgatado
    pedido_id     INTEGER PRIMARY KEY REFERENCES fato_pedido (pedido_id),
    resgatado_em  TEXT    NOT NULL
);
