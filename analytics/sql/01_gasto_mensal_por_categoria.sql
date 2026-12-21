-- Gasto de cada categoria por mês, a parte dela no mês e a variação sobre o mês anterior.
-- Técnicas: CTE, SUM() OVER (PARTITION BY) e LAG().
WITH mensal AS (
    SELECT t.ano_mes, c.nome AS categoria, SUM(f.valor_centavos) AS total_centavos
    FROM dw.fato_transacao f
    JOIN dw.dim_tempo t ON t.data_id = f.data_id
    JOIN dw.dim_categoria c ON c.categoria_id = f.categoria_id
    JOIN dw.dim_tipo tp ON tp.tipo_id = f.tipo_id
    WHERE tp.tipo = 'expense'
    GROUP BY t.ano_mes, c.nome
)
SELECT
    ano_mes,
    categoria,
    ROUND(total_centavos / 100.0, 2) AS total,
    ROUND(100.0 * total_centavos / SUM(total_centavos) OVER (PARTITION BY ano_mes), 1) AS parte_do_mes_pct,
    ROUND((total_centavos - LAG(total_centavos) OVER (PARTITION BY categoria ORDER BY ano_mes)) / 100.0, 2) AS variacao_mes_anterior
FROM mensal
ORDER BY ano_mes, total DESC, categoria;
