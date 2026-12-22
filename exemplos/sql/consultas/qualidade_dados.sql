-- Regras de qualidade: cada linha devolve a regra e quantos registros a violam (esperado: 0).
SELECT 'tentativa sem pedido' AS regra, COUNT(*) AS violacoes
FROM fato_tentativa_emissao AS t LEFT JOIN fato_pedido AS p USING (pedido_id)
WHERE p.pedido_id IS NULL
UNION ALL
SELECT 'tentativa antes do pedido', COUNT(*)
FROM fato_tentativa_emissao AS t JOIN fato_pedido AS p USING (pedido_id)
WHERE t.tentativa_em < p.pedido_em
UNION ALL
SELECT 'resgate sem voucher emitido', COUNT(*)
FROM fato_resgate AS r
WHERE NOT EXISTS (SELECT 1 FROM fato_tentativa_emissao AS t
                  WHERE t.pedido_id = r.pedido_id AND t.status = 'sucesso')
UNION ALL
SELECT 'resgate antes da emissão', COUNT(*)
FROM fato_resgate AS r
JOIN (SELECT pedido_id, MIN(tentativa_em) AS emitido_em
      FROM fato_tentativa_emissao WHERE status = 'sucesso' GROUP BY pedido_id) AS e USING (pedido_id)
WHERE r.resgatado_em < e.emitido_em;
