-- Taxa de falha de emissão por parceiro, no grão certo e no grão errado.
-- taxa_falha_real_pct  = pedidos cujo status final é 'falha' / pedidos enviados ao parceiro
-- taxa_por_linha_pct   = tentativas com 'falha' / tentativas (infla com retentativas)
WITH finais AS (
    SELECT pedido_id, status
    FROM (
        SELECT
            pedido_id,
            status,
            ROW_NUMBER() OVER (
                PARTITION BY pedido_id
                ORDER BY tentativa_em DESC, CASE status WHEN 'sucesso' THEN 1 ELSE 0 END DESC
            ) AS rn
        FROM fato_tentativa_emissao
    )
    WHERE rn = 1
),
por_linha AS (
    SELECT p.parceiro_id,
           COUNT(*)                                      AS tentativas,
           SUM(CASE WHEN t.status = 'falha' THEN 1 ELSE 0 END) AS tentativas_com_falha
    FROM fato_tentativa_emissao AS t
    JOIN fato_pedido AS p USING (pedido_id)
    GROUP BY p.parceiro_id
),
por_pedido AS (
    SELECT p.parceiro_id,
           COUNT(*)                                      AS pedidos,
           SUM(CASE WHEN f.status = 'falha' THEN 1 ELSE 0 END) AS pedidos_com_falha
    FROM finais AS f
    JOIN fato_pedido AS p USING (pedido_id)
    GROUP BY p.parceiro_id
)
SELECT d.nome                                                         AS parceiro,
       pp.pedidos,
       pp.pedidos_com_falha,
       ROUND(100.0 * pp.pedidos_com_falha / pp.pedidos, 2)            AS taxa_falha_real_pct,
       ROUND(100.0 * pl.tentativas_com_falha / pl.tentativas, 2)      AS taxa_por_linha_pct
FROM por_pedido AS pp
JOIN por_linha  AS pl USING (parceiro_id)
JOIN dim_parceiro AS d USING (parceiro_id)
ORDER BY taxa_falha_real_pct DESC, parceiro;
