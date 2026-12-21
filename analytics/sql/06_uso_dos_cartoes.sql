-- Uso do limite de cada cartão (fotografia do dia da carga) e quanto foi gasto nele no mês atual
-- e, em média, nos 6 meses anteriores.
-- Técnicas: CTEs, agregação condicional por período e junção com a fotografia.
WITH janela AS (  -- o mês atual (o da última transação) e os 6 anteriores
    SELECT DISTINCT ano_mes FROM dw.dim_tempo
    WHERE data_id <= (SELECT MAX(data_id) FROM dw.fato_transacao)
    ORDER BY ano_mes DESC
    LIMIT 7
),
atual AS (
    SELECT MAX(ano_mes) AS mes_atual FROM janela
),
gastos AS (
    SELECT f.conta_id,
           SUM(CASE WHEN t.ano_mes = a.mes_atual THEN f.valor_centavos ELSE 0 END) AS mes_atual_centavos,
           SUM(CASE WHEN t.ano_mes < a.mes_atual THEN f.valor_centavos ELSE 0 END) AS anteriores_centavos
    FROM dw.fato_transacao f
    JOIN dw.dim_tempo t ON t.data_id = f.data_id
    CROSS JOIN atual a
    WHERE f.tipo_id = (SELECT tipo_id FROM dw.dim_tipo WHERE tipo = 'expense')
      AND t.ano_mes IN (SELECT ano_mes FROM janela)
    GROUP BY f.conta_id
)
SELECT
    c.nome AS cartao,
    ROUND(c.limite_total_centavos / 100.0, 2) AS limite_total,
    ROUND(c.limite_usado_centavos / 100.0, 2) AS limite_usado,
    c.uso_pct,
    ROUND(COALESCE(g.mes_atual_centavos, 0) / 100.0, 2) AS gasto_mes_atual,
    ROUND(COALESCE(g.anteriores_centavos, 0) / 100.0 / ((SELECT COUNT(*) FROM janela) - 1), 2) AS media_6_meses
FROM dw.foto_cartao c
LEFT JOIN gastos g ON g.conta_id = c.conta_id
ORDER BY c.uso_pct DESC, cartao;
