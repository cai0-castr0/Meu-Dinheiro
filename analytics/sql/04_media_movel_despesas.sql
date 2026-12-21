-- Despesa total por mês e a média móvel de 3 meses (o mês e os dois anteriores).
-- Técnicas: CTE com todos os meses e AVG() OVER (ORDER BY ... ROWS BETWEEN 2 PRECEDING AND CURRENT ROW).
WITH meses AS (
    SELECT DISTINCT ano_mes FROM dw.dim_tempo
),
despesas AS (
    SELECT t.ano_mes, SUM(f.valor_centavos) AS total_centavos
    FROM dw.fato_transacao f
    JOIN dw.dim_tempo t ON t.data_id = f.data_id
    JOIN dw.dim_tipo tp ON tp.tipo_id = f.tipo_id
    WHERE tp.tipo = 'expense'
    GROUP BY t.ano_mes
),
serie AS (
    SELECT m.ano_mes, COALESCE(d.total_centavos, 0) AS total_centavos
    FROM meses m LEFT JOIN despesas d ON d.ano_mes = m.ano_mes
)
SELECT
    ano_mes,
    ROUND(total_centavos / 100.0, 2) AS despesa,
    ROUND(AVG(total_centavos) OVER (ORDER BY ano_mes ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) / 100.0, 2) AS media_movel_3m,
    COUNT(*) OVER (ORDER BY ano_mes ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) AS meses_na_media
FROM serie
ORDER BY ano_mes;
