-- Progresso de cada meta e quanto falta guardar por mês para chegar no prazo.
-- Técnicas: aritmética de datas portável (EXTRACT), GREATEST e CASE.
WITH metas AS (
    SELECT m.*,
           (EXTRACT(YEAR FROM m.data_limite) - EXTRACT(YEAR FROM m.data_foto)) * 12
             + (EXTRACT(MONTH FROM m.data_limite) - EXTRACT(MONTH FROM m.data_foto)) AS meses_restantes
    FROM dw.foto_meta m
)
SELECT
    titulo AS meta,
    prioridade,
    ROUND(valor_alvo_centavos / 100.0, 2) AS alvo,
    ROUND(valor_guardado_centavos / 100.0, 2) AS guardado,
    progresso_pct,
    data_limite,
    CAST(meses_restantes AS INTEGER) AS meses_restantes,
    CASE
        WHEN valor_guardado_centavos >= valor_alvo_centavos THEN 0
        ELSE ROUND((valor_alvo_centavos - valor_guardado_centavos) / 100.0 / GREATEST(meses_restantes, 1), 2)
    END AS guardar_por_mes
FROM metas
ORDER BY progresso_pct DESC, meta;
