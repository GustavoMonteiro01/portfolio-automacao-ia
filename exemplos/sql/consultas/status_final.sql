-- Status final de cada pedido: a tentativa mais recente vence.
-- Empate no mesmo horário: 'sucesso' vence 'falha' (mesma regra do Python).
WITH ordenadas AS (
    SELECT
        t.pedido_id,
        t.status,
        t.tentativa_em,
        ROW_NUMBER() OVER (
            PARTITION BY t.pedido_id
            ORDER BY t.tentativa_em DESC, CASE t.status WHEN 'sucesso' THEN 1 ELSE 0 END DESC
        ) AS rn
    FROM fato_tentativa_emissao AS t
)
SELECT pedido_id, status, tentativa_em
FROM ordenadas
WHERE rn = 1
ORDER BY pedido_id;
