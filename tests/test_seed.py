"""scripts/seed.py: dados fictícios coerentes, reproduzíveis e nunca dentro de dados/."""
import sqlite3
from datetime import date

import pytest
import seed

from backend import banco

HOJE = date(2026, 12, 21)


@pytest.fixture(scope="module")
def gerado(tmp_path_factory):
    caminho = tmp_path_factory.mktemp("seed") / "demo.db"
    resumo = seed.gerar(caminho, semente=42, anos=3, hoje=HOJE)
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    yield caminho, resumo, con
    con.close()


def test_mesma_semente_mesmo_resultado(tmp_path):
    a = seed.exportar_json(_gera(tmp_path / "a.db"), tmp_path / "a.json")
    b = seed.exportar_json(_gera(tmp_path / "b.db"), tmp_path / "b.json")
    assert a == b
    c = seed.exportar_json(_gera(tmp_path / "c.db", semente=7), tmp_path / "c.json")
    assert c["transacoes"] != a["transacoes"]


def _gera(caminho, semente=42):
    seed.gerar(caminho, semente=semente, anos=1, hoje=HOJE)
    return caminho


def test_volume_e_periodo(gerado):
    _, resumo, con = gerado
    assert resumo["transacoes"] > 600
    minimo, maximo = con.execute("SELECT min(data), max(data) FROM transacoes").fetchone()
    assert minimo >= "2023-12-01" and maximo <= HOJE.isoformat()
    meses = con.execute("SELECT count(DISTINCT substr(data, 1, 7)) FROM transacoes").fetchone()[0]
    assert meses == 37


def test_saldos_batem_com_a_historia(gerado):
    _, resumo, con = gerado
    for conta in con.execute("SELECT id, saldo FROM contas"):
        i = conta["id"]
        receitas = con.execute("SELECT COALESCE(SUM(valor), 0) FROM transacoes WHERE conta_id = ? AND tipo = 'income'", (i,)).fetchone()[0]
        despesas = con.execute("SELECT COALESCE(SUM(valor), 0) FROM transacoes WHERE conta_id = ? AND tipo = 'expense'", (i,)).fetchone()[0]
        aportes = con.execute("SELECT COALESCE(SUM(valor), 0) FROM aportes_meta WHERE conta_id = ?", (i,)).fetchone()[0]
        pagas = con.execute("SELECT COALESCE(SUM(valor), 0) FROM pagamentos_fatura WHERE conta_id = ?", (i,)).fetchone()[0]
        assert pagas == pytest.approx(resumo["faturas_pagas"][i])
        esperado = resumo["saldos_iniciais"][i] + receitas - despesas - aportes - resumo["faturas_pagas"][i]
        assert conta["saldo"] == pytest.approx(esperado, abs=0.01)
        assert conta["saldo"] >= 0


def test_cartoes_e_metas_coerentes(gerado):
    _, _, con = gerado
    for c in con.execute("SELECT limite_total, limite_usado FROM cartoes"):
        assert 0 <= c["limite_usado"] <= c["limite_total"]
    for m in con.execute("SELECT id, valor_alvo, valor_atual FROM metas"):
        soma = con.execute("SELECT COALESCE(SUM(valor), 0) FROM aportes_meta WHERE meta_id = ?", (m["id"],)).fetchone()[0]
        assert m["valor_atual"] == pytest.approx(soma)
        assert m["valor_atual"] <= m["valor_alvo"]


def test_categoria_combina_com_o_tipo(gerado):
    _, _, con = gerado
    erradas = con.execute("SELECT count(*) FROM transacoes t JOIN categorias c ON c.chave = t.categoria "
                          "WHERE c.tipo <> t.tipo").fetchone()[0]
    assert erradas == 0
    assert con.execute("SELECT count(*) FROM transacoes WHERE tipo = 'income' AND cartao_id IS NOT NULL").fetchone()[0] == 0


def test_banco_gerado_funciona_na_api(gerado, pasta_banco):
    from conftest import ApiV1
    caminho, _, _ = gerado
    destino = pasta_banco / "meu-dinheiro.db"
    destino.write_bytes(caminho.read_bytes())
    assert banco.inicializar() is False  # banco existente: não grava os dados de exemplo por cima
    api = ApiV1()
    estado = api.estado()
    assert len(estado["transacoes"]) > 600 and estado["precisaMigrarLocalStorage"] is False
    conta = estado["contas"][0]["id"]
    assert api.lancar(10, "conta", conta)[0] == 200


@pytest.mark.parametrize("caminho", ["dados/qualquer.db", "dados/meu-dinheiro.db", "dados/sub/x.db"])
def test_recusa_gravar_em_dados(caminho):
    alvo = seed.RAIZ / caminho
    with pytest.raises(seed.ErroSeed):
        seed.gerar(alvo, hoje=HOJE)
    assert not alvo.exists() or caminho == "dados/meu-dinheiro.db"


def test_nao_sobrescreve_sem_forcar(tmp_path):
    caminho = tmp_path / "x.db"
    caminho.write_text("algo")
    with pytest.raises(seed.ErroSeed):
        seed.gerar(caminho, hoje=HOJE)
    assert caminho.read_text() == "algo"


def test_linha_de_comando(tmp_path, capsys):
    assert seed.main(["--saida", str(tmp_path / "cli.db"), "--anos", "1", "--hoje", "2026-12-21",
                      "--json", str(tmp_path / "cli.json")]) == 0
    assert (tmp_path / "cli.json").exists()
    assert seed.main(["--saida", str(seed.RAIZ / "dados" / "x.db")]) == 2
