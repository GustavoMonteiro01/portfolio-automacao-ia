-- =============================================================================
-- Painel de Saldos dos Programas · 04 · Conferência de consistência
-- -----------------------------------------------------------------------------
-- Rodar antes de liberar a tela e depois todo dia (a API usa 4.1 a 4.4 para os
-- alertas). As consultas 4.1, 4.2, 4.3 e 4.5 têm de voltar VAZIAS.
-- =============================================================================

-- 4.1 Saldo atual diferente da soma de todo o extrato do programa
--     Se aparecer, o saldo histórico daquele programa sai errado.
SELECT h.programa_id, h.nome,
       s.saldo_principal + s.saldo_areas      AS saldo_atual,
       COALESCE(x.soma_extrato, 0)            AS soma_extrato,
       s.saldo_principal + s.saldo_areas - COALESCE(x.soma_extrato, 0) AS diferenca
FROM vw_programa h
JOIN vw_saldo_programa_atual s ON s.programa_id = h.programa_id
LEFT JOIN (SELECT programa_id, SUM(valor) AS soma_extrato FROM vw_extrato_programa GROUP BY programa_id) x
       ON x.programa_id = h.programa_id
WHERE s.saldo_principal + s.saldo_areas <> COALESCE(x.soma_extrato, 0)
ORDER BY ABS(s.saldo_principal + s.saldo_areas - COALESCE(x.soma_extrato, 0)) DESC;

-- 4.2 Códigos de lançamento sem tipo no mapa (aparecem como NAO_MAPEADO)
SELECT codigo_origem, COUNT(*) AS lancamentos, SUM(valor) AS valor,
       MIN(data_hora) AS primeiro, MAX(data_hora) AS ultimo
FROM vw_extrato_programa
WHERE tipo = 'NAO_MAPEADO'
GROUP BY codigo_origem
ORDER BY lancamentos DESC;

-- 4.3 Transferências que não zeram no programa e no dia (um lado faltando)
SELECT programa_id, data_lancamento, SUM(valor) AS soma, COUNT(*) AS lancamentos
FROM vw_extrato_programa
WHERE tipo = 'TRANSFERENCIA'
GROUP BY programa_id, data_lancamento
HAVING SUM(valor) <> 0;

-- 4.4 Programa desativado com saldo
SELECT h.programa_id, h.nome, s.saldo_principal + s.saldo_areas AS saldo
FROM vw_programa h JOIN vw_saldo_programa_atual s ON s.programa_id = h.programa_id
WHERE h.ativo = 0 AND s.saldo_principal + s.saldo_areas <> 0;

-- 4.5 Saldo das áreas: soma das áreas diferente do saldo_areas do programa,
--     ou saldo de uma área diferente da soma dos lançamentos dela
SELECT s.programa_id, 'SOMA_AREAS' AS conferencia, s.saldo_areas AS esperado, COALESCE(a.soma, 0) AS encontrado
FROM vw_saldo_programa_atual s
LEFT JOIN (SELECT programa_id, SUM(saldo) AS soma FROM vw_saldo_area_atual GROUP BY programa_id) a
       ON a.programa_id = s.programa_id
WHERE s.saldo_areas <> COALESCE(a.soma, 0)
UNION ALL
SELECT sa.programa_id, 'AREA_' || CAST(sa.area_id AS VARCHAR(20)), sa.saldo, COALESCE(x.soma, 0)
FROM vw_saldo_area_atual sa
LEFT JOIN (SELECT area_id, SUM(valor) AS soma FROM vw_extrato_programa WHERE area_id IS NOT NULL GROUP BY area_id) x
       ON x.area_id = sa.area_id
WHERE sa.saldo <> COALESCE(x.soma, 0);

-- 4.6 Total de hoje igual ao relatório de referência baixado no mesmo momento
--     (comparar à mão com o arquivo do admin no dia da homologação)
SELECT COUNT(*) AS programas, SUM(saldo_principal) AS conta_principal,
       SUM(saldo_areas) AS areas, SUM(saldo_principal + saldo_areas) AS total
FROM vw_saldo_programa_atual;
