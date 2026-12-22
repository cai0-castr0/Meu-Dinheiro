"""Meu Dinheiro Analytics: ETL, esquema estrela, consultas SQL, previsão, fluxo Prefect e painel."""

import os
from datetime import date

import pytest

pd = pytest.importorskip("pandas")
pytest.importorskip("duckdb")
pytest.importorskip("pyarrow")

from conftest import RAIZ, URL_POSTGRES, _url_pg

from analytics import consultas, etl, previsao

HOJE = date(2026, 12, 21)


@pytest.fixture(scope="module", autouse=True)
def prefect_isolado(tmp_path_factory):
    """Prefect com pasta própria e sem telemetria (nunca usa o ~/.prefect de quem roda os testes)."""
    chaves = ("PREFECT_HOME", "PREFECT_API_URL", "PREFECT_SERVER_ANALYTICS_ENABLED", "PREFECT_SERVER_EPHEMERAL_STARTUP_TIMEOUT_SECONDS")
    antes = {k: os.environ.get(k) for k in chaves}
    os.environ["PREFECT_HOME"] = str(tmp_path_factory.mktemp("prefect"))
    os.environ.pop("PREFECT_API_URL", None)
    os.environ["PREFECT_SERVER_ANALYTICS_ENABLED"] = "false"
    # O servidor temporário do Prefect tem 20 s para subir. Com a máquina ocupada (suíte inteira, CI) ele
    # passava disso e o teste falhava com "Timed out while attempting to connect to ephemeral Prefect API server".
    os.environ["PREFECT_SERVER_EPHEMERAL_STARTUP_TIMEOUT_SECONDS"] = "180"
    yield
    for k, v in antes.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


@pytest.fixture(scope="module")
def origem(tmp_path_factory):
    return etl.banco_ficticio(tmp_path_factory.mktemp("analytics"), semente=7, anos=2, hoje=HOJE)


@pytest.fixture(scope="module")
def brutos(origem):
    return etl.extrair(origem)


@pytest.fixture(scope="module")
def tabelas(brutos):
    t = etl.transformar(brutos, HOJE)
    etl.validar(t)
    return t


@pytest.fixture(scope="module")
def parquet(tabelas, tmp_path_factory):
    pasta = tmp_path_factory.mktemp("parquet")
    etl.carregar(tabelas, f"parquet:{pasta}")
    return pasta


def test_nunca_le_nem_grava_em_dados(tabelas):
    with pytest.raises(etl.ErroEtl, match="nunca lê dados/"):
        etl.extrair(f"sqlite:///{RAIZ / 'dados' / 'meu-dinheiro.db'}")
    with pytest.raises(etl.ErroEtl, match="não encontrado"):
        etl.extrair("sqlite:////tmp/nao-existe-analytics.db")
    for destino in (f"parquet:{RAIZ / 'dados' / 'dw'}", f"duckdb:{RAIZ / 'dados' / 'dw.duckdb'}"):
        with pytest.raises(etl.ErroEtl, match="dados/"):
            etl.carregar(tabelas, destino)
    assert not (RAIZ / "dados" / "dw").exists() and not (RAIZ / "dados" / "dw.duckdb").exists()


def test_esquema_estrela_bate_com_a_origem(brutos, tabelas):
    fato, tx = tabelas["fato_transacao"], brutos["transacoes"]
    assert len(fato) == len(tx) > 300
    tipos = tabelas["dim_tipo"].set_index("tipo_id")["tipo"]
    por_tipo = fato.groupby(fato["tipo_id"].map(tipos))["valor_centavos"].sum().to_dict()
    assert por_tipo == tx.groupby("tipo")["valor_centavos"].sum().to_dict()  # centavos: soma exata
    assert fato["valor_assinado_centavos"].sum() == por_tipo["income"] - por_tipo["expense"]
    # dim_tempo: um dia por linha, sem buracos, do 1º dia do primeiro mês ao fim do mês de hoje
    dias = pd.to_datetime(tabelas["dim_tempo"]["data"])
    assert dias.is_monotonic_increasing and (dias.diff().dropna() == pd.Timedelta(days=1)).all()
    assert dias.iloc[0].day == 1 and dias.iloc[-1] == pd.Timestamp("2026-12-31")
    # origem: transação de cartão aponta para o cartão; de conta, para a conta
    contas = tabelas["dim_conta"].set_index("conta_id")
    juntos = fato.join(contas, on="conta_id").set_index("transacao_id")
    for linha in tx.itertuples():
        origem = juntos.loc[linha.id]
        if pd.notna(linha.cartao_id):
            assert (origem["origem"], origem["origem_id"]) == ("cartao", linha.cartao_id)
        else:
            assert (origem["origem"], origem["origem_id"]) == ("conta", linha.conta_id)
    assert set(tabelas["foto_meta"]["valor_guardado_centavos"]) == set(
        brutos["aportes"].groupby("meta_id")["valor_centavos"].sum().reindex(brutos["metas"]["id"], fill_value=0))


def test_limpeza_dos_dados(brutos):
    sujos = {k: v.copy() for k, v in brutos.items()}
    tx = sujos["transacoes"]
    extra = pd.DataFrame([
        {**tx.iloc[0].to_dict(), "id": 90001, "titulo": "  Padaria   do   bairro ", "categoria": "apagada"},
        {**tx.iloc[0].to_dict(), "id": 90002, "valor_centavos": 0},          # valor zerado: fora
        {**tx.iloc[0].to_dict(), "id": 90003, "tipo": "transfer"},          # tipo inválido: fora
        tx.iloc[1].to_dict(),                                               # duplicada: fica uma
    ])
    sujos["transacoes"] = pd.concat([tx, extra], ignore_index=True)
    t = etl.transformar(sujos, HOJE)
    etl.validar(t)
    fato = t["fato_transacao"]
    assert len(fato) == len(tx) + 1
    linha = fato[fato["transacao_id"] == 90001].iloc[0]
    assert linha["titulo"] == "Padaria do bairro"
    cat = t["dim_categoria"].set_index("categoria_id").loc[linha["categoria_id"]]
    assert cat["chave"] == etl.SEM_CATEGORIA and cat["nome"] == "Sem categoria"


def test_validar_barra_chave_solta(tabelas):
    quebrado = dict(tabelas)
    quebrado["fato_transacao"] = tabelas["fato_transacao"].assign(categoria_id=999)
    with pytest.raises(etl.ErroEtl, match="dim_categoria inexistente"):
        etl.validar(quebrado)
    repetido = dict(tabelas)
    repetido["dim_tipo"] = pd.concat([tabelas["dim_tipo"]] * 2)
    with pytest.raises(etl.ErroEtl, match="repetido"):
        etl.validar(repetido)


def _normal(v):
    """Compara valores vindos de bancos diferentes: 550000 == 550000.0, datas pelo AAAA-MM-DD, vazio == None."""
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if hasattr(v, "isoformat"):
        return str(v)[:10]
    return str(v)


def _iguais(a, b):
    for nome in etl.ORDEM:
        x, y = a[nome].reset_index(drop=True), b[nome].reset_index(drop=True)
        assert list(x.columns) == list(y.columns), nome
        assert len(x) == len(y), nome
        for coluna in x.columns:
            assert [_normal(v) for v in x[coluna]] == [_normal(v) for v in y[coluna]], f"{nome}.{coluna}"


def test_parquet_e_duckdb_devolvem_o_mesmo(tabelas, parquet, tmp_path):
    _iguais(tabelas, consultas.ler_tabelas(f"parquet:{parquet}"))
    arquivo = tmp_path / "analytics.duckdb"
    etl.carregar(tabelas, f"duckdb:{arquivo}")
    etl.carregar(tabelas, f"duckdb:{arquivo}")  # recarregar substitui (não duplica)
    _iguais(tabelas, consultas.ler_tabelas(f"duckdb:{arquivo}"))
    import duckdb

    con = duckdb.connect(str(arquivo), read_only=True)
    restricoes = dict(con.execute("SELECT constraint_type, COUNT(*) FROM duckdb_constraints() "
                                  "WHERE schema_name = 'dw' AND constraint_type IN ('PRIMARY KEY', 'FOREIGN KEY') GROUP BY 1").fetchall())
    con.close()
    assert restricoes == {"PRIMARY KEY": len(etl.ORDEM), "FOREIGN KEY": sum(len(f) for _, f in etl.CHAVES.values())}


def test_consultas_sql(tabelas):
    q = consultas.Consultas(tabelas)
    try:
        assert len(consultas.listar()) >= 8
        for nome in consultas.listar():
            assert consultas.descricao(nome), f"{nome} sem comentário explicando"
            assert not q.rodar(nome).empty, nome
        fato, tipos = tabelas["fato_transacao"], tabelas["dim_tipo"].set_index("tipo")["tipo_id"]
        despesa = fato.loc[fato["tipo_id"] == tipos["expense"], "valor_centavos"].sum() / 100
        mensal = q.rodar("02_receita_despesa_mensal")
        assert mensal["despesa"].sum() == pytest.approx(despesa)
        assert mensal["saldo_acumulado"].iloc[-1] == pytest.approx(mensal["saldo"].sum())
        assert q.rodar("01_gasto_mensal_por_categoria")["total"].sum() == pytest.approx(despesa)
        assert q.rodar("01_gasto_mensal_por_categoria").groupby("ano_mes")["parte_do_mes_pct"].sum().between(99.5, 100.5).all()
        movel = q.rodar("04_media_movel_despesas")
        assert movel["media_movel_3m"].iloc[2] == pytest.approx(movel["despesa"].iloc[:3].mean(), abs=0.01)
        ranking = q.rodar("03_ranking_categorias_por_ano")
        assert (ranking.groupby("ano")["posicao"].min() == 1).all()
        assert (q.rodar("08_maiores_gastos_do_mes").groupby("ano_mes")["posicao"].max() <= 3).all()
        metas = q.rodar("07_progresso_das_metas")
        assert len(metas) == len(tabelas["foto_meta"]) and (metas["guardar_por_mes"] >= 0).all()
    finally:
        q.fechar()


@pytest.mark.skipif(not URL_POSTGRES, reason="defina MD_TESTE_POSTGRES para testar no PostgreSQL")
def test_warehouse_postgres_igual_ao_duckdb(tabelas):
    from sqlalchemy import create_engine, text

    admin = create_engine(URL_POSTGRES, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS md_analytics WITH (FORCE)"))
        c.execute(text("CREATE DATABASE md_analytics"))
    url = _url_pg("md_analytics")
    try:
        etl.carregar(tabelas, url)
        etl.carregar(tabelas, url)  # de novo: troca o schema inteiro numa transação
        _iguais(tabelas, consultas.ler_tabelas(url))
        q = consultas.Consultas(tabelas)
        for nome in consultas.listar():  # o mesmo SQL dá o mesmo resultado nos dois bancos
            a, b = q.rodar(nome), consultas.rodar_no_postgres(url, nome)
            assert list(a.columns) == list(b.columns), nome
            assert [[_normal(v) for v in linha] for linha in a.itertuples(index=False)] == \
                   [[_normal(v) for v in linha] for linha in b.itertuples(index=False)], nome
        q.fechar()
    finally:
        with admin.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS md_analytics WITH (FORCE)"))
        admin.dispose()


def test_previsao_metodos_e_backtest(tabelas):
    meses = pd.period_range("2024-01", periods=20, freq="M").strftime("%Y-%m")
    constante = pd.Series([1000.0] * 20, index=meses)
    for metodo in previsao.METODOS:
        assert previsao.prever(constante, metodo) == pytest.approx(1000)
    assert previsao.prever(constante.iloc[:2], "media_3m") is None
    assert previsao.prever(constante.iloc[:14], "sazonal") is None
    assert previsao.prever(pd.Series([100.0, 200.0, 600.0]), "ponderada") == pytest.approx((100 + 400 + 1800) / 6)
    # série que se repete todo ano: o método sazonal acerta em cheio e vence
    sazonal = pd.Series([1000.0 + 500 * (i % 12 == 11) for i in range(30)], index=pd.period_range("2024-01", periods=30, freq="M").strftime("%Y-%m"))
    comparacao = previsao.backtest(sazonal).set_index("metodo")
    assert comparacao.loc["sazonal", "mae"] == 0 and comparacao["mae"].idxmin() == "sazonal"

    r = previsao.previsao(tabelas)
    assert r.mes == "2026-12" and r.metodo in previsao.METODOS and r.valor > 0
    assert r.mae == r.comparacao["mae"].min()
    assert "R$" in r.explicacao and "2026-12" in r.explicacao
    assert previsao.reais(1234.5) == "R$ 1.234,50"


def test_fluxo_prefect(origem, tmp_path):
    """Roda o fluxo de verdade (o Prefect sobe um servidor temporário só para o teste)."""
    pytest.importorskip("prefect")
    from analytics import fluxo

    linhas = fluxo.etl_meu_dinheiro(destino=f"parquet:{tmp_path}", origem=origem, hoje=HOJE)
    estado = fluxo.etl_meu_dinheiro(destino=f"parquet:{RAIZ / 'dados' / 'x'}", origem=origem, hoje=HOJE, return_state=True)
    assert linhas["fato_transacao"] > 300 and (tmp_path / "fato_transacao.parquet").exists()
    assert estado.is_failed() and not (RAIZ / "dados" / "x").exists()  # a trava de dados/ derruba o fluxo


def test_painel_streamlit(parquet, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    monkeypatch.setenv("MD_ANALYTICS_FONTE", f"parquet:{parquet}")
    app = AppTest.from_file(str(RAIZ / "analytics" / "painel.py"), default_timeout=60).run()
    assert not app.exception
    titulos = [s.value for s in app.subheader]
    for t in ("Receita × despesa por mês", "Gasto por categoria no período", "Uso do limite dos cartões",
              "Progresso das metas", "Previsão de gasto do mês atual"):
        assert t in titulos
    assert any(m.label.startswith("Despesa prevista") for m in app.metric)

    monkeypatch.setenv("MD_ANALYTICS_FONTE", "parquet:/tmp/pasta-que-nao-existe-analytics")
    vazio = AppTest.from_file(str(RAIZ / "analytics" / "painel.py"), default_timeout=60).run()
    assert not vazio.exception and "Ainda não há dados" in vazio.warning[0].value


def test_retry_so_para_falha_passageira():
    pytest.importorskip("prefect")
    from analytics import fluxo

    class Estado:
        def __init__(self, erro):
            self.erro = erro

        def result(self):
            raise self.erro

    assert fluxo.vale_tentar_de_novo(None, None, Estado(ConnectionError("warehouse subindo"))) is True
    assert fluxo.vale_tentar_de_novo(None, None, Estado(etl.ErroEtl("destino em dados/"))) is False
