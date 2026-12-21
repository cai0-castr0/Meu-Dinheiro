-- As categorias que mais gastaram em cada ano, com a posição no ranking.
-- Técnicas: RANK() OVER (PARTITION BY ... ORDER BY ...).
WITH anual AS (
    SELECT t.ano, c.nome AS categoria, SUM(f.valor_centavos) AS total_centavos, COUNT(*) AS compras
    FROM dw.fato_transacao f
    JOIN dw.dim_tempo t ON t.data_id = f.data_id
    JOIN dw.dim_categoria c ON c.categoria_id = f.categoria_id
    WHERE f.tipo_id = (SELECT tipo_id FROM dw.dim_tipo WHERE tipo = 'expense')
    GROUP BY t.ano, c.nome
)
SELECT
    ano,
    RANK() OVER (PARTITION BY ano ORDER BY total_centavos DESC) AS posicao,
    categoria,
    ROUND(total_centavos / 100.0, 2) AS total,
    compras,
    ROUND(total_centavos / 100.0 / compras, 2) AS ticket_medio
FROM anual
ORDER BY ano, posicao, categoria;
