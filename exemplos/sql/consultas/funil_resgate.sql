-- Funil por catálogo: pedidos -> vouchers emitidos -> vouchers resgatados.
WITH emitidos AS (
    SELECT DISTINCT pedido_id FROM fato_tentativa_emissao WHERE status = 'sucesso'
)
SELECT c.nome                                             AS catalogo,
       COUNT(p.pedido_id)                                 AS pedidos,
       COUNT(e.pedido_id)                                 AS emitidos,
       COUNT(r.pedido_id)                                 AS resgatados,
       ROUND(100.0 * COUNT(r.pedido_id) / NULLIF(COUNT(e.pedido_id), 0), 2) AS taxa_resgate_pct
FROM fato_pedido AS p
JOIN dim_catalogo AS c USING (catalogo_id)
LEFT JOIN emitidos     AS e ON e.pedido_id = p.pedido_id
LEFT JOIN fato_resgate AS r ON r.pedido_id = p.pedido_id
GROUP BY c.nome
ORDER BY catalogo;
