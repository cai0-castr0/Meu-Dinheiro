-- Os 3 maiores gastos de cada um dos últimos 6 meses.
-- Técnicas: ROW_NUMBER() OVER (PARTITION BY ... ORDER BY ...) e filtro sobre a janela.
WITH ultimos AS (
    SELECT DISTINCT t.ano_mes FROM dw.dim_tempo t
    WHERE t.data_id <= (SELECT MAX(data_id) FROM dw.fato_transacao)
    ORDER BY t.ano_mes DESC
    LIMIT 6
),
numerados AS (
    SELECT t.ano_mes, f.titulo, c.nome AS categoria, f.valor_centavos, t.data,
           ROW_NUMBER() OVER (PARTITION BY t.ano_mes ORDER BY f.valor_centavos DESC, f.transacao_id) AS n
    FROM dw.fato_transacao f
    JOIN dw.dim_tempo t ON t.data_id = f.data_id
    JOIN dw.dim_categoria c ON c.categoria_id = f.categoria_id
    WHERE f.tipo_id = (SELECT tipo_id FROM dw.dim_tipo WHERE tipo = 'expense')
      AND t.ano_mes IN (SELECT ano_mes FROM ultimos)
)
SELECT ano_mes, n AS posicao, titulo, categoria, data, ROUND(valor_centavos / 100.0, 2) AS valor
FROM numerados
WHERE n <= 3
ORDER BY ano_mes DESC, posicao;
