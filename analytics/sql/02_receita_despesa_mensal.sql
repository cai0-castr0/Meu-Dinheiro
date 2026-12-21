-- Receita, despesa e saldo de cada mês, com o saldo acumulado desde o início.
-- Técnicas: CTE com todos os meses (inclusive os sem movimento), FILTER/CASE e SUM() OVER (ORDER BY).
WITH meses AS (
    SELECT DISTINCT ano_mes FROM dw.dim_tempo
),
movimento AS (
    SELECT t.ano_mes,
           SUM(CASE WHEN tp.tipo = 'income' THEN f.valor_centavos ELSE 0 END) AS receita_centavos,
           SUM(CASE WHEN tp.tipo = 'expense' THEN f.valor_centavos ELSE 0 END) AS despesa_centavos
    FROM dw.fato_transacao f
    JOIN dw.dim_tempo t ON t.data_id = f.data_id
    JOIN dw.dim_tipo tp ON tp.tipo_id = f.tipo_id
    GROUP BY t.ano_mes
)
SELECT
    m.ano_mes,
    ROUND(COALESCE(v.receita_centavos, 0) / 100.0, 2) AS receita,
    ROUND(COALESCE(v.despesa_centavos, 0) / 100.0, 2) AS despesa,
    ROUND((COALESCE(v.receita_centavos, 0) - COALESCE(v.despesa_centavos, 0)) / 100.0, 2) AS saldo,
    ROUND(SUM(COALESCE(v.receita_centavos, 0) - COALESCE(v.despesa_centavos, 0)) OVER (ORDER BY m.ano_mes) / 100.0, 2) AS saldo_acumulado
FROM meses m
LEFT JOIN movimento v ON v.ano_mes = m.ano_mes
ORDER BY m.ano_mes;
