"""scripts/migrar_banco_v1.py: um banco da v1 vira um banco da v2 com os mesmos dados."""
import hashlib
import sqlite3
from datetime import date

import migrar_banco_v1 as mig
import pytest
import seed
from conftest import URL_POSTGRES, ApiV2
from fastapi.testclient import TestClient

from api.config import Config
from api.main import criar_app
from api.migracoes import atualizar, voltar
from backend import banco, rotas

HOJE = date(2026, 12, 21)


def _hash(caminho):
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


def _estado_v1(caminho, monkeypatch):
    monkeypatch.setattr(banco, "ARQUIVO_BANCO", caminho)
    status, estado = rotas.atender("GET", "/api/estado", {}, registrar=lambda *a: None)
    assert status == 200
    return estado


def _api_v2(url):
    app = criar_app(Config(url_banco=url))
    return app, ApiV2(TestClient(app, base_url="http://localhost"))


def _sem(estado, *chaves):
    for c in estado["contas"]:
        for k in chaves:
            c.pop(k, None)
    estado.pop("sincronizacao", None)
    return estado


@pytest.fixture
def banco_v1(tmp_path):
    caminho = tmp_path / "v1.db"
    seed.gerar(caminho, semente=11, anos=2, hoje=HOJE)
    return caminho


def test_mesmos_dados_depois_de_migrar(banco_v1, tmp_path, monkeypatch, pasta_banco):
    antes = _hash(banco_v1)
    estado_v1 = _estado_v1(banco_v1, monkeypatch)
    relatorio = mig.migrar(banco_v1, tmp_path / "v2.db")
    assert _hash(banco_v1) == antes, "a origem não pode mudar"
    assert relatorio["transacoes"] == len(estado_v1["transacoes"]) and relatorio["ajustes"] == []
    app, api = _api_v2(f"sqlite:///{tmp_path / 'v2.db'}")
    estado_v2 = api.estado()
    assert _sem(estado_v2, "saldoInicial") == _sem(estado_v1)
    app.state.banco.fechar()


def test_saldo_inicial_fecha_com_as_transacoes(banco_v1, tmp_path, pasta_banco):
    mig.migrar(banco_v1, tmp_path / "v2.db")
    app, api = _api_v2(f"sqlite:///{tmp_path / 'v2.db'}")
    estado = api.estado()
    for conta in estado["contas"]:
        efeito = sum(t["valor"] if t["tipo"] == "income" else -t["valor"]
                     for t in estado["transacoes"] if t["origemTipo"] == "conta" and t["origemId"] == conta["id"])
        con = sqlite3.connect(banco_v1)
        aportes = con.execute("SELECT COALESCE(SUM(valor), 0) FROM aportes_meta WHERE conta_id = ?", (conta["id"],)).fetchone()[0]
        faturas = con.execute("SELECT COALESCE(SUM(valor), 0) FROM pagamentos_fatura WHERE conta_id = ?", (conta["id"],)).fetchone()[0]
        con.close()
        assert conta["saldo"] == pytest.approx(conta["saldoInicial"] + efeito - aportes - faturas, abs=0.01)
    # e a regra nova vale no banco migrado: mudar o saldo inicial não apaga o efeito das transações
    c = estado["contas"][0]
    api.ok("PUT", f"/contas/{c['id']}", {"nome": c["nome"], "saldoInicial": c["saldoInicial"] + 100})
    assert api.conta(c["id"])["saldo"] == pytest.approx(c["saldo"] + 100)
    app.state.banco.fechar()


def test_banco_v1_anterior_ao_pagamento_de_fatura_tambem_migra(banco_v1, tmp_path, pasta_banco):
    con = sqlite3.connect(banco_v1)
    con.execute("DROP TABLE pagamentos_fatura")
    con.commit()
    con.close()
    mig.migrar(banco_v1, tmp_path / "v2.db")
    app, api = _api_v2(f"sqlite:///{tmp_path / 'v2.db'}")
    assert all(c["pagamentos"] == [] for c in api.estado()["cartoes"])
    app.state.banco.fechar()


def test_meta_com_valor_sem_aporte_vira_aporte_sem_conta(banco_v1, tmp_path, pasta_banco):
    con = sqlite3.connect(banco_v1)
    con.execute("UPDATE metas SET valor_atual = valor_atual + 123.45 WHERE id = 1")
    con.commit()
    con.close()
    relatorio = mig.migrar(banco_v1, tmp_path / "v2.db")
    assert len(relatorio["ajustes"]) == 1 and "aporte sem conta" in relatorio["ajustes"][0]
    app, api = _api_v2(f"sqlite:///{tmp_path / 'v2.db'}")
    m = api.meta(1)
    assert m["valorAtual"] == pytest.approx(sum(a["valor"] for a in m["aportes"]))
    app.state.banco.fechar()


def test_recusas(banco_v1, tmp_path):
    with pytest.raises(mig.ErroMigracao, match="mesmo arquivo"):
        mig.migrar(banco_v1, banco_v1)
    (tmp_path / "existe.db").write_text("x")
    with pytest.raises(mig.ErroMigracao, match="já existe"):
        mig.migrar(banco_v1, tmp_path / "existe.db")
    with pytest.raises(mig.ErroMigracao, match="não existe"):
        mig.migrar(tmp_path / "nao-existe.db", tmp_path / "novo.db")
    (tmp_path / "lixo.db").write_text("isto não é um banco")
    with pytest.raises(mig.ErroMigracao, match="não parece"):
        mig.migrar(tmp_path / "lixo.db", tmp_path / "novo.db")
    assert not (tmp_path / "novo.db").exists()


def test_linha_de_comando(banco_v1, tmp_path, capsys):
    assert mig.main(["--origem", str(banco_v1), "--destino", str(tmp_path / "cli.db")]) == 0
    assert "Migrado:" in capsys.readouterr().out
    assert mig.main(["--origem", str(banco_v1), "--destino", str(tmp_path / "cli.db")]) == 2


def test_seed_direto_na_v2(tmp_path, pasta_banco):
    seed.gerar_v2(tmp_path / "s.db", semente=3, anos=1, hoje=HOJE)
    app, api = _api_v2(f"sqlite:///{tmp_path / 's.db'}")
    assert len(api.estado()["transacoes"]) > 200
    app.state.banco.fechar()


def test_alembic_sobe_desce_e_sobe(tmp_path):
    """Migração reversível: downgrade apaga tudo, upgrade recria igual."""
    url = f"sqlite:///{tmp_path / 'alembic.db'}"
    atualizar(url)
    voltar(url)
    con = sqlite3.connect(tmp_path / "alembic.db")
    restantes = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")} - {"alembic_version", "sqlite_sequence"}
    con.close()
    assert restantes == set()
    atualizar(url)


@pytest.mark.skipif(not URL_POSTGRES, reason="defina MD_TESTE_POSTGRES para testar no PostgreSQL")
def test_migra_para_postgres(banco_v1, monkeypatch, pasta_banco):
    from conftest import _url_pg
    from sqlalchemy import create_engine, text
    admin = create_engine(URL_POSTGRES, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS md_migracao"))
        c.execute(text("CREATE DATABASE md_migracao"))
    try:
        estado_v1 = _estado_v1(banco_v1, monkeypatch)
        mig.migrar(banco_v1, _url_pg("md_migracao"))
        app, api = _api_v2(_url_pg("md_migracao"))
        assert _sem(api.estado(), "saldoInicial") == _sem(estado_v1)
        # ids copiados à mão: a sequência precisa continuar depois deles
        conta = api.nova_conta("Depois da migração", 10)
        assert conta > max(c["id"] for c in estado_v1["contas"])
        app.state.banco.fechar()
        atualizar(_url_pg("md_migracao"))
        voltar(_url_pg("md_migracao"))
    finally:
        with admin.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS md_migracao WITH (FORCE)"))
        admin.dispose()
