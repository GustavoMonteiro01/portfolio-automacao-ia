-- =============================================================================
-- Painel de Saldos dos Programas · 03 · Consultas da tela
-- -----------------------------------------------------------------------------
-- Sem tabela de foto: o saldo de uma data D é
--     saldo atual − soma dos lançamentos com data_lancamento > D
-- Período (de, ate]: lançamentos com data_lancamento > :de e <= :ate.
-- Movimento = qualquer tipo menos TRANSFERENCIA (que não muda o saldo total).
--
-- Parâmetros (a API resolve; NULL = sem filtro):
--   :de, :ate        DATE      período. Saldo inicial = fim do dia :de
--   :escopo          VARCHAR   'ATIVO' (padrão) | 'FORA' | 'TODOS'
--   :escopo_dias     INTEGER   180
--   :vertical        VARCHAR   vertical exata ou NULL
--   :busca           VARCHAR   parte do nome ou da URL, ou NULL
--   :programa_id      BIGINT    um programa ou NULL
-- A consulta 3.7 tem parâmetros próprios, descritos nela.
--
-- Referência PostgreSQL 16, validada em testes/teste_automatico.py.
-- Pontos que mudam no MySQL 8: ver docs/implantacao.md (generate_series, date_trunc, intervalo).
-- =============================================================================


-- -----------------------------------------------------------------------------
-- 3.1 PROGRAMAS · 1 linha por programa (tabela, indicadores, alertas, CSV)
--     Os indicadores do topo são a soma destas linhas (regras_endpoint.md §3).
-- -----------------------------------------------------------------------------
WITH p AS (
    SELECT CAST(:de AS DATE) AS de, CAST(:ate AS DATE) AS ate,
           CAST(:escopo AS VARCHAR(10)) AS escopo, CAST(:escopo_dias AS INTEGER) AS escopo_dias,
           CAST(:vertical AS VARCHAR(200)) AS vertical, CAST(:busca AS VARCHAR(200)) AS busca,
           CAST(:programa_id AS BIGINT) AS programa_id
),
mov AS (                                   -- tudo depois de :de, por programa
    SELECT e.programa_id,
        SUM(e.valor)                                                                          AS depois_de,
        SUM(CASE WHEN e.data_lancamento > p.ate THEN e.valor ELSE 0 END)                       AS depois_ate,
        SUM(CASE WHEN e.data_lancamento > p.ate AND e.conta = 'PRINCIPAL' THEN e.valor ELSE 0 END) AS depois_ate_principal,
        SUM(CASE WHEN e.conta = 'PRINCIPAL' THEN e.valor ELSE 0 END)                           AS depois_de_principal,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo <> 'TRANSFERENCIA' AND e.valor > 0 THEN  e.valor ELSE 0 END) AS entradas,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo <> 'TRANSFERENCIA' AND e.valor < 0 THEN -e.valor ELSE 0 END) AS saidas,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo = 'CREDITO'         THEN e.valor ELSE 0 END) AS creditos,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo = 'ESTORNO_RESGATE' THEN e.valor ELSE 0 END) AS estornos_resgate,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo = 'RESGATE'         THEN e.valor ELSE 0 END) AS resgates,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo = 'ESTORNO_CREDITO' THEN e.valor ELSE 0 END) AS estornos_credito,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo = 'EXPIRACAO'       THEN e.valor ELSE 0 END) AS expiracoes,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo = 'AJUSTE'          THEN e.valor ELSE 0 END) AS ajustes,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo = 'NAO_MAPEADO'     THEN e.valor ELSE 0 END) AS nao_mapeados,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo <> 'TRANSFERENCIA' THEN 1 ELSE 0 END)       AS lancamentos,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo =  'TRANSFERENCIA' THEN 1 ELSE 0 END)       AS transferencias
    FROM vw_extrato_programa e CROSS JOIN p
    WHERE e.data_lancamento > p.de
    GROUP BY e.programa_id
),
ult AS (                                   -- último movimento até :ate (sem transferência)
    SELECT programa_id, data_lancamento AS ultimo_movimento, tipo AS ultimo_tipo
    FROM (
        SELECT e.programa_id, e.data_lancamento, e.tipo,
               ROW_NUMBER() OVER (PARTITION BY e.programa_id ORDER BY e.data_hora DESC, e.lancamento_id DESC) AS rn
        FROM vw_extrato_programa e CROSS JOIN p
        WHERE e.tipo <> 'TRANSFERENCIA' AND e.data_lancamento <= p.ate
    ) x
    WHERE rn = 1
),
ritmo AS (                                 -- saídas dos 90 dias até :ate
    SELECT e.programa_id, SUM(-e.valor) AS saidas_90d
    FROM vw_extrato_programa e CROSS JOIN p
    WHERE e.tipo <> 'TRANSFERENCIA' AND e.valor < 0
      AND e.data_lancamento > p.ate - 90 AND e.data_lancamento <= p.ate
    GROUP BY e.programa_id
),
linhas AS (
    SELECT
        h.programa_id, h.nome, h.vertical, h.url, h.ativo,
        s.saldo_principal + s.saldo_areas - COALESCE(m.depois_ate, 0)                AS saldo_final,
        s.saldo_principal - COALESCE(m.depois_ate_principal, 0)                      AS saldo_principal_final,
        s.saldo_areas - (COALESCE(m.depois_ate, 0) - COALESCE(m.depois_ate_principal, 0)) AS saldo_areas_final,
        s.saldo_principal + s.saldo_areas - COALESCE(m.depois_de, 0)                 AS saldo_inicial,
        COALESCE(m.entradas, 0)          AS entradas,
        COALESCE(m.saidas, 0)            AS saidas,
        COALESCE(m.creditos, 0)          AS creditos,
        COALESCE(m.estornos_resgate, 0)  AS estornos_resgate,
        COALESCE(m.resgates, 0)          AS resgates,
        COALESCE(m.estornos_credito, 0)  AS estornos_credito,
        COALESCE(m.expiracoes, 0)        AS expiracoes,
        COALESCE(m.ajustes, 0)           AS ajustes,
        COALESCE(m.nao_mapeados, 0)      AS nao_mapeados,
        COALESCE(m.lancamentos, 0)       AS lancamentos,
        COALESCE(m.transferencias, 0)    AS transferencias,
        u.ultimo_movimento, u.ultimo_tipo,
        p.ate - u.ultimo_movimento       AS dias_sem_movimento,
        COALESCE(r.saidas_90d, 0) / 90.0 AS ritmo_diario,
        CASE WHEN u.ultimo_movimento IS NULL                     THEN 'NUNCA'
             WHEN u.ultimo_movimento >= p.ate - p.escopo_dias    THEN 'ATIVO'
             ELSE 'FORA' END             AS escopo
    FROM vw_programa h
    JOIN vw_saldo_programa_atual s ON s.programa_id = h.programa_id
    CROSS JOIN p
    LEFT JOIN mov   m ON m.programa_id = h.programa_id
    LEFT JOIN ult   u ON u.programa_id = h.programa_id
    LEFT JOIN ritmo r ON r.programa_id = h.programa_id
    WHERE (p.vertical   IS NULL OR h.vertical = p.vertical)
      AND (p.busca      IS NULL OR POSITION(LOWER(p.busca) IN LOWER(h.nome || ' ' || COALESCE(h.url, ''))) > 0)
      AND (p.programa_id IS NULL OR h.programa_id = p.programa_id)
)
SELECT
    l.*,
    l.saldo_final - l.saldo_inicial AS variacao,
    CASE WHEN l.saldo_inicial <> 0 THEN (l.saldo_final - l.saldo_inicial) / l.saldo_inicial END AS variacao_pct,
    CASE WHEN l.ritmo_diario > 0 THEN l.saldo_final / l.ritmo_diario END                         AS cobertura_dias,
    CASE WHEN l.saldo_final > l.saldo_inicial THEN 'SUBIU'
         WHEN l.saldo_final < l.saldo_inicial THEN 'CAIU'
         WHEN l.lancamentos > 0               THEN 'COMPENSADO'
         ELSE 'SEM_ALTERACAO' END                                                                AS situacao
FROM linhas l CROSS JOIN p
WHERE l.escopo <> 'NUNCA'
  AND (p.escopo = 'TODOS' OR l.escopo = p.escopo)
ORDER BY l.saldo_final DESC, l.nome;


-- -----------------------------------------------------------------------------
-- 3.2 CASCATA · composição do período por tipo de lançamento
--     Mesmo recorte da 3.1. Ajuste vem em duas linhas (entradas e saídas).
-- -----------------------------------------------------------------------------
WITH p AS (
    SELECT CAST(:de AS DATE) AS de, CAST(:ate AS DATE) AS ate,
           CAST(:escopo AS VARCHAR(10)) AS escopo, CAST(:escopo_dias AS INTEGER) AS escopo_dias,
           CAST(:vertical AS VARCHAR(200)) AS vertical, CAST(:busca AS VARCHAR(200)) AS busca,
           CAST(:programa_id AS BIGINT) AS programa_id
),
alvo AS (
    SELECT h.programa_id
    FROM vw_programa h CROSS JOIN p
    JOIN (SELECT e.programa_id, MAX(e.data_lancamento) AS ultimo
          FROM vw_extrato_programa e CROSS JOIN p
          WHERE e.tipo <> 'TRANSFERENCIA' AND e.data_lancamento <= p.ate
          GROUP BY e.programa_id) u ON u.programa_id = h.programa_id
    WHERE (p.vertical   IS NULL OR h.vertical = p.vertical)
      AND (p.busca      IS NULL OR POSITION(LOWER(p.busca) IN LOWER(h.nome || ' ' || COALESCE(h.url, ''))) > 0)
      AND (p.programa_id IS NULL OR h.programa_id = p.programa_id)
      AND (p.escopo = 'TODOS'
           OR (p.escopo = 'ATIVO' AND u.ultimo >= p.ate - p.escopo_dias)
           OR (p.escopo = 'FORA'  AND u.ultimo <  p.ate - p.escopo_dias))
)
SELECT e.tipo,
       CASE WHEN e.valor >= 0 THEN 'ENTRADA' ELSE 'SAIDA' END AS sentido,
       SUM(e.valor)                   AS valor,
       COUNT(*)                       AS lancamentos,
       COUNT(DISTINCT e.programa_id)   AS programas
FROM vw_extrato_programa e
JOIN alvo a ON a.programa_id = e.programa_id
CROSS JOIN p
WHERE e.data_lancamento > p.de AND e.data_lancamento <= p.ate
GROUP BY e.tipo, CASE WHEN e.valor >= 0 THEN 'ENTRADA' ELSE 'SAIDA' END
ORDER BY e.tipo, sentido;


-- -----------------------------------------------------------------------------
-- 3.3 SÉRIE · saldo no fim de cada dia, semana ou mês + entradas e saídas
--     :agrupar = 'day' | 'week' | 'month' (semana começa na segunda)
--     Mesmo recorte da 3.1 (com :programa_id vira a série do painel do programa).
-- -----------------------------------------------------------------------------
WITH p AS (
    SELECT CAST(:de AS DATE) AS de, CAST(:ate AS DATE) AS ate,
           CAST(:escopo AS VARCHAR(10)) AS escopo, CAST(:escopo_dias AS INTEGER) AS escopo_dias,
           CAST(:vertical AS VARCHAR(200)) AS vertical, CAST(:busca AS VARCHAR(200)) AS busca,
           CAST(:programa_id AS BIGINT) AS programa_id, CAST(:agrupar AS VARCHAR(5)) AS agrupar
),
alvo AS (
    SELECT h.programa_id
    FROM vw_programa h CROSS JOIN p
    JOIN (SELECT e.programa_id, MAX(e.data_lancamento) AS ultimo
          FROM vw_extrato_programa e CROSS JOIN p
          WHERE e.tipo <> 'TRANSFERENCIA' AND e.data_lancamento <= p.ate
          GROUP BY e.programa_id) u ON u.programa_id = h.programa_id
    WHERE (p.vertical   IS NULL OR h.vertical = p.vertical)
      AND (p.busca      IS NULL OR POSITION(LOWER(p.busca) IN LOWER(h.nome || ' ' || COALESCE(h.url, ''))) > 0)
      AND (p.programa_id IS NULL OR h.programa_id = p.programa_id)
      AND (p.escopo = 'TODOS'
           OR (p.escopo = 'ATIVO' AND u.ultimo >= p.ate - p.escopo_dias)
           OR (p.escopo = 'FORA'  AND u.ultimo <  p.ate - p.escopo_dias))
),
atual AS (
    SELECT SUM(s.saldo_principal + s.saldo_areas) AS total
    FROM vw_saldo_programa_atual s JOIN alvo a ON a.programa_id = s.programa_id
),
dia AS (                                   -- movimento por dia depois de :de
    SELECT e.data_lancamento AS data,
           SUM(e.valor) AS liquido,
           SUM(CASE WHEN e.tipo <> 'TRANSFERENCIA' AND e.valor > 0 THEN  e.valor ELSE 0 END) AS entradas,
           SUM(CASE WHEN e.tipo <> 'TRANSFERENCIA' AND e.valor < 0 THEN -e.valor ELSE 0 END) AS saidas,
           SUM(CASE WHEN e.tipo <> 'TRANSFERENCIA' THEN 1 ELSE 0 END) AS lancamentos
    FROM vw_extrato_programa e JOIN alvo a ON a.programa_id = e.programa_id CROSS JOIN p
    WHERE e.data_lancamento > p.de
    GROUP BY e.data_lancamento
),
balde AS (
    SELECT GREATEST(CAST(b AS DATE), p.de + 1) AS inicio,
           LEAST(CAST(b + CAST('1 ' || p.agrupar AS INTERVAL) AS DATE) - 1, p.ate) AS fim
    FROM p, generate_series(date_trunc(p.agrupar, CAST(p.de + 1 AS TIMESTAMP)),
                            CAST(p.ate AS TIMESTAMP),
                            CAST('1 ' || p.agrupar AS INTERVAL)) AS b
)
SELECT b.inicio, b.fim,
       (SELECT total FROM atual) - COALESCE((SELECT SUM(d.liquido) FROM dia d WHERE d.data > b.fim), 0) AS saldo_fim,
       COALESCE(SUM(d.entradas), 0)    AS entradas,
       COALESCE(SUM(d.saidas), 0)      AS saidas,
       COALESCE(SUM(d.lancamentos), 0) AS lancamentos
FROM balde b
LEFT JOIN dia d ON d.data BETWEEN b.inicio AND b.fim
GROUP BY b.inicio, b.fim
ORDER BY b.inicio;


-- -----------------------------------------------------------------------------
-- 3.4 MINIGRÁFICO · saldo de cada programa no fim das 12 semanas até :ate
--     :programa_ids = lista de ids da página atual da tabela
-- -----------------------------------------------------------------------------
WITH p AS (SELECT CAST(:ate AS DATE) AS ate),
fins AS (SELECT p.ate - 7 * k AS fim FROM p, generate_series(0, 11) AS k),
corte AS (SELECT MIN(fim) AS menor FROM fins)
SELECT s.programa_id, f.fim,
       s.saldo_principal + s.saldo_areas
       - COALESCE((SELECT SUM(e.valor) FROM vw_extrato_programa e
                   WHERE e.programa_id = s.programa_id AND e.data_lancamento > f.fim), 0) AS saldo
FROM vw_saldo_programa_atual s CROSS JOIN fins f
WHERE s.programa_id IN (:programa_ids)
ORDER BY s.programa_id, f.fim;


-- -----------------------------------------------------------------------------
-- 3.5 EXTRATO DO PROGRAMA · lançamentos do período com saldo depois de cada um
--     saldo_depois = saldo total do programa depois do instante do lançamento.
--     Lançamentos no mesmo instante (os dois lados de uma transferência)
--     mostram o mesmo saldo, sem o "degrau" intermediário.
--     :limite, :offset para paginar (padrão 50). Mais recente primeiro.
-- -----------------------------------------------------------------------------
WITH p AS (SELECT CAST(:de AS DATE) AS de, CAST(:ate AS DATE) AS ate, CAST(:programa_id AS BIGINT) AS programa_id),
lanc AS (
    SELECT e.*,
           s.saldo_principal + s.saldo_areas
           - SUM(e.valor) OVER (ORDER BY e.data_hora DESC RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
           + SUM(e.valor) OVER (PARTITION BY e.data_hora)                                   AS saldo_depois
    FROM vw_extrato_programa e
    JOIN vw_saldo_programa_atual s ON s.programa_id = e.programa_id
    CROSS JOIN p
    WHERE e.programa_id = p.programa_id AND e.data_lancamento > p.de
)
SELECT l.lancamento_id, l.data_hora, l.data_lancamento, l.tipo, l.codigo_origem, l.conta,
       l.area_id, a.nome AS area_nome, l.valor, l.saldo_depois,
       l.descricao, l.pedido_id, l.destino, l.origem, l.usuario
FROM lanc l
LEFT JOIN vw_area a ON a.area_id = l.area_id
CROSS JOIN p
WHERE l.data_lancamento <= p.ate
ORDER BY l.data_hora DESC, l.lancamento_id DESC
LIMIT :limite OFFSET :offset;


-- -----------------------------------------------------------------------------
-- 3.6 ÁREAS DO PROGRAMA · saldo e movimento da conta principal e de cada área
-- -----------------------------------------------------------------------------
WITH p AS (SELECT CAST(:de AS DATE) AS de, CAST(:ate AS DATE) AS ate, CAST(:programa_id AS BIGINT) AS programa_id),
contas AS (
    SELECT s.programa_id, CAST(NULL AS BIGINT) AS area_id, 'Conta principal' AS nome, s.saldo_principal AS saldo_atual
    FROM vw_saldo_programa_atual s CROSS JOIN p WHERE s.programa_id = p.programa_id
    UNION ALL
    SELECT sa.programa_id, sa.area_id, a.nome, sa.saldo
    FROM vw_saldo_area_atual sa JOIN vw_area a ON a.area_id = sa.area_id CROSS JOIN p
    WHERE sa.programa_id = p.programa_id
),
mov AS (
    SELECT e.area_id,
        SUM(e.valor) AS depois_de,
        SUM(CASE WHEN e.data_lancamento > p.ate THEN e.valor ELSE 0 END) AS depois_ate,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo <> 'TRANSFERENCIA' AND e.valor > 0 THEN  e.valor ELSE 0 END) AS entradas,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo <> 'TRANSFERENCIA' AND e.valor < 0 THEN -e.valor ELSE 0 END) AS saidas,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo =  'TRANSFERENCIA' AND e.valor > 0 THEN  e.valor ELSE 0 END) AS transf_recebida,
        SUM(CASE WHEN e.data_lancamento <= p.ate AND e.tipo =  'TRANSFERENCIA' AND e.valor < 0 THEN -e.valor ELSE 0 END) AS transf_enviada
    FROM vw_extrato_programa e CROSS JOIN p
    WHERE e.programa_id = p.programa_id AND e.data_lancamento > p.de
    GROUP BY e.area_id
)
SELECT c.area_id, c.nome,
       c.saldo_atual - COALESCE(m.depois_de, 0)  AS saldo_inicial,
       COALESCE(m.entradas, 0)                   AS entradas,
       COALESCE(m.saidas, 0)                     AS saidas,
       COALESCE(m.transf_recebida, 0)            AS transf_recebida,
       COALESCE(m.transf_enviada, 0)             AS transf_enviada,
       c.saldo_atual - COALESCE(m.depois_ate, 0) AS saldo_final
FROM contas c
LEFT JOIN mov m ON (m.area_id = c.area_id) OR (m.area_id IS NULL AND c.area_id IS NULL)
ORDER BY c.area_id IS NOT NULL, saldo_final DESC;


-- -----------------------------------------------------------------------------
-- 3.7 MOVIMENTAÇÕES · todos os lançamentos do período, de todos os programas
--     Mesmo recorte da 3.1 + filtros próprios (NULL = todos):
--     :tipo, :conta ('PRINCIPAL'|'AREAS'), :origem, :valor_min (valor absoluto)
--     :limite, :offset. Total de linhas: trocar o SELECT final por COUNT(*).
-- -----------------------------------------------------------------------------
WITH p AS (
    SELECT CAST(:de AS DATE) AS de, CAST(:ate AS DATE) AS ate,
           CAST(:escopo AS VARCHAR(10)) AS escopo, CAST(:escopo_dias AS INTEGER) AS escopo_dias,
           CAST(:vertical AS VARCHAR(200)) AS vertical, CAST(:busca AS VARCHAR(200)) AS busca,
           CAST(:programa_id AS BIGINT) AS programa_id,
           CAST(:tipo AS VARCHAR(20)) AS tipo, CAST(:conta AS VARCHAR(10)) AS conta,
           CAST(:origem AS VARCHAR(20)) AS origem, CAST(:valor_min AS NUMERIC(18,2)) AS valor_min
),
alvo AS (
    SELECT h.programa_id, h.nome
    FROM vw_programa h CROSS JOIN p
    JOIN (SELECT e.programa_id, MAX(e.data_lancamento) AS ultimo
          FROM vw_extrato_programa e CROSS JOIN p
          WHERE e.tipo <> 'TRANSFERENCIA' AND e.data_lancamento <= p.ate
          GROUP BY e.programa_id) u ON u.programa_id = h.programa_id
    WHERE (p.vertical   IS NULL OR h.vertical = p.vertical)
      AND (p.busca      IS NULL OR POSITION(LOWER(p.busca) IN LOWER(h.nome || ' ' || COALESCE(h.url, ''))) > 0)
      AND (p.programa_id IS NULL OR h.programa_id = p.programa_id)
      AND (p.escopo = 'TODOS'
           OR (p.escopo = 'ATIVO' AND u.ultimo >= p.ate - p.escopo_dias)
           OR (p.escopo = 'FORA'  AND u.ultimo <  p.ate - p.escopo_dias))
),
lanc AS (
    SELECT e.*, a.nome AS programa_nome,
           s.saldo_principal + s.saldo_areas
           - SUM(e.valor) OVER (PARTITION BY e.programa_id ORDER BY e.data_hora DESC
                                RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
           + SUM(e.valor) OVER (PARTITION BY e.programa_id, e.data_hora)                     AS saldo_programa_depois
    FROM vw_extrato_programa e
    JOIN alvo a ON a.programa_id = e.programa_id
    JOIN vw_saldo_programa_atual s ON s.programa_id = e.programa_id
    CROSS JOIN p
    WHERE e.data_lancamento > p.de
)
SELECT l.lancamento_id, l.data_hora, l.programa_id, l.programa_nome, l.tipo, l.codigo_origem,
       l.conta, ar.nome AS area_nome, l.valor, l.saldo_programa_depois,
       l.descricao, l.pedido_id, l.destino, l.origem, l.usuario
FROM lanc l
LEFT JOIN vw_area ar ON ar.area_id = l.area_id
CROSS JOIN p
WHERE l.data_lancamento <= p.ate
  AND (p.tipo      IS NULL OR l.tipo   = p.tipo)
  AND (p.conta     IS NULL OR l.conta  = p.conta)
  AND (p.origem    IS NULL OR l.origem = p.origem)
  AND (p.valor_min IS NULL OR ABS(l.valor) >= p.valor_min)
ORDER BY l.data_hora DESC, l.lancamento_id DESC
LIMIT :limite OFFSET :offset;


-- -----------------------------------------------------------------------------
-- 3.8 FLUXO (fase 2, Sankey) · resgates do período por programa e destino
--     Mesmo recorte da 3.2. Fica útil quando `destino` vier preenchido.
-- -----------------------------------------------------------------------------
WITH p AS (
    SELECT CAST(:de AS DATE) AS de, CAST(:ate AS DATE) AS ate,
           CAST(:escopo AS VARCHAR(10)) AS escopo, CAST(:escopo_dias AS INTEGER) AS escopo_dias,
           CAST(:vertical AS VARCHAR(200)) AS vertical, CAST(:busca AS VARCHAR(200)) AS busca,
           CAST(:programa_id AS BIGINT) AS programa_id
),
alvo AS (
    SELECT h.programa_id
    FROM vw_programa h CROSS JOIN p
    JOIN (SELECT e.programa_id, MAX(e.data_lancamento) AS ultimo
          FROM vw_extrato_programa e CROSS JOIN p
          WHERE e.tipo <> 'TRANSFERENCIA' AND e.data_lancamento <= p.ate
          GROUP BY e.programa_id) u ON u.programa_id = h.programa_id
    WHERE (p.vertical   IS NULL OR h.vertical = p.vertical)
      AND (p.busca      IS NULL OR POSITION(LOWER(p.busca) IN LOWER(h.nome || ' ' || COALESCE(h.url, ''))) > 0)
      AND (p.programa_id IS NULL OR h.programa_id = p.programa_id)
      AND (p.escopo = 'TODOS'
           OR (p.escopo = 'ATIVO' AND u.ultimo >= p.ate - p.escopo_dias)
           OR (p.escopo = 'FORA'  AND u.ultimo <  p.ate - p.escopo_dias))
)
SELECT h.nome AS origem, COALESCE(e.destino, 'NAO_INFORMADO') AS destino,
       SUM(-e.valor) AS valor, COUNT(*) AS lancamentos
FROM vw_extrato_programa e
JOIN alvo a ON a.programa_id = e.programa_id
JOIN vw_programa h ON h.programa_id = e.programa_id
CROSS JOIN p
WHERE e.tipo = 'RESGATE' AND e.data_lancamento > p.de AND e.data_lancamento <= p.ate
GROUP BY h.nome, COALESCE(e.destino, 'NAO_INFORMADO')
ORDER BY valor DESC;
