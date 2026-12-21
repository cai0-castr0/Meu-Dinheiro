-- Orçamento x realizado: média mensal gasta nos últimos 12 meses fechados de cada categoria
-- contra o limite mensal dela, e em quantos desses meses o limite estourou.
-- Técnicas: CTEs encadeadas, CROSS JOIN com a lista de meses e agregação condicional.
WITH ultimo AS (
    SELECT MAX(ano_mes) AS mes_atual FROM dw.dim_tempo
    WHERE data_id <= (SELECT MAX(data_id) FROM dw.fato_transacao)
),
meses AS (
    SELECT DISTINCT t.ano_mes
    FROM dw.dim_tempo t, ultimo u
    WHERE t.ano_mes < u.mes_atual
    ORDER BY t.ano_mes DESC
    LIMIT 12
),
gasto AS (
    SELECT t.ano_mes, f.categoria_id, SUM(f.valor_centavos) AS total_centavos
    FROM dw.fato_transacao f
    JOIN dw.dim_tempo t ON t.data_id = f.data_id
    WHERE t.ano_mes IN (SELECT ano_mes FROM meses)
    GROUP BY t.ano_mes, f.categoria_id
),
grade AS (
    SELECT m.ano_mes, c.categoria_id, c.nome, c.limite_mensal_centavos, COALESCE(g.total_centavos, 0) AS total_centavos
    FROM meses m
    CROSS JOIN dw.dim_categoria c
    LEFT JOIN gasto g ON g.ano_mes = m.ano_mes AND g.categoria_id = c.categoria_id
    WHERE c.tipo = 'expense' AND c.limite_mensal_centavos > 0
)
SELECT
    nome AS categoria,
    ROUND(MAX(limite_mensal_centavos) / 100.0, 2) AS limite_mensal,
    ROUND(AVG(total_centavos) / 100.0, 2) AS media_gasta,
    ROUND(100.0 * AVG(total_centavos) / MAX(limite_mensal_centavos), 1) AS uso_medio_pct,
    SUM(CASE WHEN total_centavos > limite_mensal_centavos THEN 1 ELSE 0 END) AS meses_estourados,
    COUNT(*) AS meses_analisados
FROM grade
GROUP BY nome
ORDER BY uso_medio_pct DESC, categoria;
