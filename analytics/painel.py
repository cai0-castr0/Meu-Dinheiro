"""Painel do Meu Dinheiro Analytics (Streamlit). Só dados FICTÍCIOS.

    streamlit run analytics/painel.py

De onde vêm os dados (a primeira que funcionar):
  1. MD_ANALYTICS_FONTE: parquet:PASTA, duckdb:ARQUIVO, URL do PostgreSQL ou URL https de uma pasta Parquet
  2. os Parquet publicados pelo workflow diário do GitHub Actions (branch analytics-publicado)
  3. um ETL feito na hora sobre um banco gerado pelo seed
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # no Streamlit Cloud o app roda como script

from analytics import consultas, etl, previsao  # noqa: E402

PUBLICADO = "https://raw.githubusercontent.com/cai0-castr0/Meu-Dinheiro/analytics-publicado"
AZUL, LARANJA = "#257de0", "#f47230"  # receita e despesa (paleta categórica validada, slots 1 e 2)
COR_TIPO = alt.Scale(domain=["Receita", "Despesa"], range=[AZUL, LARANJA])


@st.cache_data(ttl=3600, show_spinner="Carregando os dados fictícios...")
def carregar(fonte: str | None) -> tuple[dict[str, pd.DataFrame], str]:
    if fonte:
        return consultas.ler_tabelas(fonte), fonte.split("@")[-1]
    try:
        return consultas.ler_tabelas(PUBLICADO), "Parquet publicado pelo GitHub Actions"
    except Exception:  # sem internet ou ainda não publicado: gera na hora
        with tempfile.TemporaryDirectory() as pasta:
            tabelas = etl.transformar(etl.extrair(etl.banco_ficticio(pasta)))
        etl.validar(tabelas)
        return tabelas, "ETL feito agora sobre o seed"


def reais(v: float) -> str:
    return previsao.reais(float(v))


def eixo_reais(titulo: str | None = None) -> alt.Axis:
    return alt.Axis(title=titulo, format=",.0f", labelExpr="'R$ ' + replace(datum.label, ',', '.')", grid=True,
                    domain=False, ticks=False)  # a cor da grade é a do tema do Streamlit (claro ou escuro)


def main():
    st.set_page_config(page_title="Meu Dinheiro Analytics", layout="wide")
    try:
        tabelas, origem = carregar(os.environ.get("MD_ANALYTICS_FONTE"))
    except Exception as erro:  # ex.: no docker compose, o primeiro ETL ainda não terminou
        st.title("Meu Dinheiro Analytics")
        st.warning("Ainda não há dados no warehouse. O pipeline está rodando o primeiro ETL: recarregue a página em instantes.")
        st.caption(f"Detalhe: {type(erro).__name__}")
        st.stop()
    q = consultas.Consultas(tabelas)

    st.title("Meu Dinheiro Analytics")
    st.caption(f"Dados **fictícios** gerados pelo seed do projeto (nunca dados reais). Fonte: {origem}. "
               "As consultas SQL estão em `analytics/sql/` e rodam iguais no DuckDB e no PostgreSQL.")

    mensal = q.rodar("02_receita_despesa_mensal")
    meses = mensal["ano_mes"].tolist()
    c1, c2 = st.columns([3, 1])
    inicio, fim = c1.select_slider("Período", options=meses, value=(meses[max(0, len(meses) - 13)], meses[-1]))
    c2.markdown(f"<br>{len(meses)} meses no total", unsafe_allow_html=True)
    no_periodo = mensal[(mensal["ano_mes"] >= inicio) & (mensal["ano_mes"] <= fim)]

    # ---- números do período
    receita, despesa = no_periodo["receita"].sum(), no_periodo["despesa"].sum()
    k = st.columns(4)
    k[0].metric("Receita no período", reais(receita))
    k[1].metric("Despesa no período", reais(despesa))
    k[2].metric("Saldo do período", reais(receita - despesa))
    k[3].metric("Taxa de poupança", f"{(receita - despesa) / receita * 100:.1f}%".replace(".", ",") if receita else "-")

    # ---- receita x despesa
    st.subheader("Receita × despesa por mês")
    st.caption(f"O último mês ({meses[-1]}) ainda está em andamento.")
    longo = no_periodo.melt(id_vars="ano_mes", value_vars=["receita", "despesa"], var_name="tipo", value_name="valor")
    longo["tipo"] = longo["tipo"].map({"receita": "Receita", "despesa": "Despesa"})
    st.altair_chart(alt.Chart(longo).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        x=alt.X("ano_mes:N", title=None, axis=alt.Axis(labelAngle=-45)),
        xOffset=alt.XOffset("tipo:N", sort=["Receita", "Despesa"]),
        y=alt.Y("valor:Q", axis=eixo_reais()),
        color=alt.Color("tipo:N", scale=COR_TIPO, legend=alt.Legend(title=None, orient="top")),
        tooltip=[alt.Tooltip("ano_mes:N", title="Mês"), alt.Tooltip("tipo:N", title="Tipo"),
                 alt.Tooltip("valor:Q", title="Valor (R$)", format=",.2f")],
    ).properties(height=300), width="stretch")

    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Saldo acumulado")
        st.altair_chart(alt.Chart(no_periodo).mark_line(strokeWidth=2, color=AZUL, point=alt.OverlayMarkDef(size=60)).encode(
            x=alt.X("ano_mes:N", title=None, axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("saldo_acumulado:Q", axis=eixo_reais()),
            tooltip=[alt.Tooltip("ano_mes:N", title="Mês"), alt.Tooltip("saldo_acumulado:Q", title="Saldo acumulado (R$)", format=",.2f")],
        ).properties(height=280), width="stretch")
    with col_b:
        st.subheader("Evolução da despesa")
        movel = q.rodar("04_media_movel_despesas")
        movel = movel[(movel["ano_mes"] >= inicio) & (movel["ano_mes"] <= fim)]
        longo = movel.melt(id_vars="ano_mes", value_vars=["despesa", "media_movel_3m"], var_name="serie", value_name="valor")
        longo["serie"] = longo["serie"].map({"despesa": "Despesa do mês", "media_movel_3m": "Média móvel de 3 meses"})
        st.altair_chart(alt.Chart(longo).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60)).encode(
            x=alt.X("ano_mes:N", title=None, axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("valor:Q", axis=eixo_reais()),
            color=alt.Color("serie:N", scale=alt.Scale(range=[LARANJA, AZUL]), legend=alt.Legend(title=None, orient="top")),
            tooltip=[alt.Tooltip("ano_mes:N", title="Mês"), alt.Tooltip("serie:N", title="Série"),
                     alt.Tooltip("valor:Q", title="R$", format=",.2f")],
        ).properties(height=280), width="stretch")

    # ---- gasto por categoria
    st.subheader("Gasto por categoria no período")
    cat = q.rodar("01_gasto_mensal_por_categoria")
    cat = cat[(cat["ano_mes"] >= inicio) & (cat["ano_mes"] <= fim)].groupby("categoria", as_index=False)["total"].sum()
    cat["parte"] = cat["total"] / cat["total"].sum() * 100
    st.altair_chart(alt.Chart(cat).mark_bar(color=LARANJA, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(
        y=alt.Y("categoria:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
        x=alt.X("total:Q", axis=eixo_reais()),
        tooltip=[alt.Tooltip("categoria:N", title="Categoria"), alt.Tooltip("total:Q", title="Total (R$)", format=",.2f"),
                 alt.Tooltip("parte:Q", title="% do gasto", format=".1f")],
    ).properties(height=320), width="stretch")

    # ---- cartões e metas
    col_c, col_d = st.columns(2)
    with col_c:
        st.subheader("Uso do limite dos cartões")
        cartoes = q.rodar("06_uso_dos_cartoes")
        st.altair_chart(alt.Chart(cartoes).mark_bar(color=AZUL, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(
            y=alt.Y("cartao:N", title=None, sort="-x", axis=alt.Axis(labelLimit=220)),
            x=alt.X("uso_pct:Q", title="% do limite usado", scale=alt.Scale(domain=[0, 100])),
            tooltip=[alt.Tooltip("cartao:N", title="Cartão"), alt.Tooltip("uso_pct:Q", title="% usado"),
                     alt.Tooltip("limite_usado:Q", title="Usado (R$)", format=",.2f"),
                     alt.Tooltip("limite_total:Q", title="Limite (R$)", format=",.2f"),
                     alt.Tooltip("gasto_mes_atual:Q", title="Gasto no mês atual (R$)", format=",.2f")],
        ).properties(height=160), width="stretch")
    with col_d:
        st.subheader("Progresso das metas")
        metas = q.rodar("07_progresso_das_metas")
        st.altair_chart(alt.Chart(metas).mark_bar(color=AZUL, cornerRadiusTopRight=4, cornerRadiusBottomRight=4).encode(
            y=alt.Y("meta:N", title=None, sort="-x", axis=alt.Axis(labelLimit=220)),
            x=alt.X("progresso_pct:Q", title="% do alvo guardado", scale=alt.Scale(domain=[0, 100])),
            tooltip=[alt.Tooltip("meta:N", title="Meta"), alt.Tooltip("progresso_pct:Q", title="% guardado"),
                     alt.Tooltip("guardado:Q", title="Guardado (R$)", format=",.2f"),
                     alt.Tooltip("alvo:Q", title="Alvo (R$)", format=",.2f"),
                     alt.Tooltip("guardar_por_mes:Q", title="Guardar por mês (R$)", format=",.2f")],
        ).properties(height=200), width="stretch")

    # ---- previsão
    st.subheader("Previsão de gasto do mês atual")
    r = previsao.previsao(tabelas)
    if r is None:
        st.info("Ainda não há meses fechados suficientes para prever.")
    else:
        p1, p2 = st.columns([1, 2])
        p1.metric(f"Despesa prevista para {r.mes}", reais(r.valor), help="Mês em andamento")
        p2.write(r.explicacao)
        p2.caption("MAE = erro absoluto médio em reais; MAPE = erro percentual médio. Cada método é testado prevendo "
                   "os últimos meses só com os meses anteriores a eles, e o de menor MAE é o usado.")
        p2.dataframe(r.comparacao.assign(metodo=r.comparacao["metodo"].map(previsao.EXPLICACAO))
                     .rename(columns={"metodo": "Método", "mae": "MAE (R$)", "mape": "MAPE (%)"}), hide_index=True)

    # ---- tabelas e SQL
    st.subheader("Consultas SQL")
    for nome in consultas.listar():
        with st.expander(nome.replace("_", " ")[3:].capitalize()):
            st.caption(consultas.descricao(nome))
            st.dataframe(q.rodar(nome), hide_index=True, width="stretch")
            st.code(consultas.sql(nome), language="sql")
    q.fechar()


main()
