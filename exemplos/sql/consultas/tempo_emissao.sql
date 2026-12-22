-- Tempo entre o pedido e o voucher emitido (primeira tentativa com sucesso), por parceiro.
WITH primeira_emissao AS (
    SELECT pedido_id, MIN(tentativa_em) AS emitido_em
    FROM fato_tentativa_emissao
    WHERE status = 'sucesso'
    GROUP BY pedido_id
)
SELECT d.nome AS parceiro,
       COUNT(*) AS pedidos_emitidos,
       ROUND(AVG((julianday(e.emitido_em) - julianday(p.pedido_em)) * 24 * 60), 1) AS minutos_medio,
       ROUND(MAX((julianday(e.emitido_em) - julianday(p.pedido_em)) * 24 * 60), 1) AS minutos_max
FROM primeira_emissao AS e
JOIN fato_pedido  AS p USING (pedido_id)
JOIN dim_parceiro AS d USING (parceiro_id)
GROUP BY d.nome
ORDER BY minutos_medio DESC;
