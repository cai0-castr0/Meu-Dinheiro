"""Pagamento de fatura do cartão (v1 e v2): dinheiro sai da conta, limite volta, nada fica negativo."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from sqlalchemy import create_engine, inspect, text

from api.migracoes import atualizar, voltar
from backend import banco


@pytest.fixture
def cenario(api_vazia):
    """Conta com R$ 1.000 e cartão (limite R$ 1.000) com uma compra de R$ 200."""
    api = api_vazia
    conta, cartao = api.nova_conta(saldo=1000), api.novo_cartao(limite=1000)
    _, compra = api.lancar(200, "cartao", cartao)
    return api, conta, cartao, compra["id"]


def pagar(api, cartao, conta, valor, **extra):
    return api.pedir("POST", f"/cartoes/{cartao}/pagamentos", {"valor": valor, "contaId": conta, **extra})


def usado(api, cartao):
    return api.cartao(cartao)["limiteUsado"]


def test_pagar_tira_da_conta_e_libera_o_limite(cenario):
    api, conta, cartao, _ = cenario
    status, r = pagar(api, cartao, conta, "150,50", data="2026-12-12")
    assert status == 200
    assert api.conta(conta)["saldo"] == pytest.approx(849.5)
    assert usado(api, cartao) == pytest.approx(49.5)
    assert api.cartao(cartao)["pagamentos"] == [{"id": r["id"], "data": "2026-12-12", "valor": 150.5, "contaId": conta}]
    assert len(api.estado()["transacoes"]) == 1, "o pagamento não pode virar despesa: a compra já é"


def test_sem_data_vale_hoje_e_conta_pode_ficar_negativa(cenario):
    api, _, cartao, _ = cenario
    conta = api.nova_conta("Quase vazia", 50)
    assert pagar(api, cartao, conta, 200)[0] == 200
    assert api.conta(conta)["saldo"] == pytest.approx(-150)
    assert api.cartao(cartao)["pagamentos"][0]["data"] == date.today().isoformat()


@pytest.mark.parametrize("corpo,trecho", [
    ({"valor": 200.01}, "não pode ser maior"), ({"valor": 0}, "no mínimo"), ({"valor": -5}, "no mínimo"),
    ({"valor": None}, "obrigatório"), ({"valor": "abc"}, "número"), ({"valor": 10, "contaId": None}, "Escolha a conta"),
    ({"valor": 10, "data": "2026-02-30"}, "Data inválida"),
])
def test_recusas_nao_mudam_nada(cenario, corpo, trecho):
    api, conta, cartao, _ = cenario
    antes = api.estado()
    status, r = api.pedir("POST", f"/cartoes/{cartao}/pagamentos", {"contaId": conta, **corpo})
    assert status == 400 and trecho in r["erro"]
    assert api.estado() == antes


def test_conta_cartao_ou_pagamento_que_nao_existe(cenario):
    api, conta, cartao, _ = cenario
    outro = api.novo_cartao("Outro")
    _, p = pagar(api, cartao, conta, 10)
    assert pagar(api, 9999, conta, 10)[0] == 404
    assert pagar(api, cartao, 9999, 10)[0] == 404
    assert api.pedir("DELETE", f"/cartoes/{cartao}/pagamentos/9999")[0] == 404
    assert api.pedir("DELETE", f"/cartoes/{outro}/pagamentos/{p['id']}")[0] == 404, "pagamento de outro cartão"
    assert api.conta(conta)["saldo"] == pytest.approx(990)


def test_fatura_zerada_nao_tem_o_que_pagar(cenario):
    api, conta, cartao, _ = cenario
    pagar(api, cartao, conta, 200)
    status, r = pagar(api, cartao, conta, 0.01)
    assert status == 400 and "não tem fatura em aberto" in r["erro"]


def test_desfazer_devolve_tudo_uma_vez_so(cenario):
    api, conta, cartao, _ = cenario
    _, p = pagar(api, cartao, conta, 200)
    api.ok("DELETE", f"/cartoes/{cartao}/pagamentos/{p['id']}")
    assert api.conta(conta)["saldo"] == pytest.approx(1000) and usado(api, cartao) == pytest.approx(200)
    assert api.pedir("DELETE", f"/cartoes/{cartao}/pagamentos/{p['id']}")[0] == 404
    assert api.conta(conta)["saldo"] == pytest.approx(1000)


def test_desfazer_nao_passa_do_limite(cenario):
    api, conta, cartao, _ = cenario
    _, p = pagar(api, cartao, conta, 200)
    api.lancar(900, "cartao", cartao)
    status, r = api.pedir("DELETE", f"/cartoes/{cartao}/pagamentos/{p['id']}")
    assert status == 409 and "passar do limite" in r["erro"]
    assert usado(api, cartao) == pytest.approx(900) and api.conta(conta)["saldo"] == pytest.approx(800)


# ------------------------------------------------- compras de uma fatura já paga
def test_apagar_compra_de_fatura_paga_nao_deixa_limite_negativo(cenario):
    api, conta, cartao, compra = cenario
    pagar(api, cartao, conta, 200)
    api.ok("DELETE", f"/transacoes/{compra}")
    assert usado(api, cartao) == 0
    api.lancar(30, "cartao", cartao)
    assert usado(api, cartao) == pytest.approx(30)


def _editar(api, id_, **campos):
    t = next(t for t in api.estado()["transacoes"] if t["id"] == id_)
    return api.pedir("PUT", f"/transacoes/{id_}", {**t, **campos})


def test_editar_compra_de_fatura_paga_conta_so_a_diferenca(cenario):
    api, conta, cartao, compra = cenario
    pagar(api, cartao, conta, 200)
    assert _editar(api, compra, titulo="Outro nome")[0] == 200
    assert usado(api, cartao) == 0, "mudar o título não pode reabrir a fatura"
    _editar(api, compra, valor=250)
    assert usado(api, cartao) == pytest.approx(50)
    _editar(api, compra, valor=100)
    assert usado(api, cartao) == 0


def test_editar_compra_acima_do_limite_continua_recusado(cenario):
    api, _, cartao, compra = cenario
    status, r = _editar(api, compra, valor=1000.01)
    assert status == 400 and "disponível R$ 1.000,00" in r["erro"]
    assert usado(api, cartao) == pytest.approx(200)
    assert _editar(api, compra, valor=1000)[0] == 200


def test_mudar_compra_paga_para_outro_cartao(cenario):
    api, conta, cartao, compra = cenario
    outro = api.novo_cartao("Outro", limite=500)
    pagar(api, cartao, conta, 200)
    assert _editar(api, compra, origemId=outro)[0] == 200
    assert usado(api, cartao) == 0 and usado(api, outro) == pytest.approx(200)


def test_limite_que_ja_estava_negativo_se_corrige_na_proxima_compra(cenario):
    """Bancos que passaram pelo erro antigo podem ter um limite usado negativo gravado."""
    api, _, cartao, _ = cenario
    if api.versao == "v1":
        with banco.transacao() as con:
            con.execute("UPDATE cartoes SET limite_usado = -200 WHERE id = ?", (cartao,))
    else:
        with api.cliente.app.state.banco.transacao() as s:
            s.execute(text("UPDATE cartoes SET limite_usado_centavos = -20000 WHERE id = :i"), {"i": cartao})
    api.lancar(30, "cartao", cartao)
    assert usado(api, cartao) == pytest.approx(30)


# ------------------------------------------------------------- apagar conta e cartão
def test_apagar_conta_guarda_o_pagamento_e_apagar_cartao_leva_junto(cenario):
    api, conta, cartao, compra = cenario
    _, p = pagar(api, cartao, conta, 50)
    api.ok("DELETE", f"/contas/{conta}")
    assert api.cartao(cartao)["pagamentos"][0]["contaId"] is None
    api.ok("DELETE", f"/cartoes/{cartao}/pagamentos/{p['id']}")  # sem conta, só o limite volta
    assert usado(api, cartao) == pytest.approx(200)
    outra = api.nova_conta("Outra", 100)
    pagar(api, cartao, outra, 60)
    api.ok("DELETE", f"/transacoes/{compra}")
    api.ok("DELETE", f"/cartoes/{cartao}")
    assert api.estado()["cartoes"] == [] and api.conta(outra)["saldo"] == pytest.approx(40)


def test_cartao_sincronizado_nao_aceita_pagamento(cenario):
    api, conta, cartao, _ = cenario
    if api.versao == "v1":
        with banco.transacao() as con:
            con.execute("UPDATE cartoes SET externo_id = 'x' WHERE id = ?", (cartao,))
    else:
        with api.cliente.app.state.banco.transacao() as s:
            s.execute(text("UPDATE cartoes SET externo_id = 'x' WHERE id = :i"), {"i": cartao})
    status, r = pagar(api, cartao, conta, 10)
    assert status == 400 and "vem do banco" in r["erro"]


def test_pagamentos_e_desfazer_simultaneos(cenario):
    api, conta, cartao, _ = cenario
    with ThreadPoolExecutor(8) as fila:
        r = list(fila.map(lambda _: pagar(api, cartao, conta, 30), range(16)))
    aceitos = [corpo["id"] for status, corpo in r if status == 200]
    assert len(aceitos) == 6, r  # 6 x 30 = 180 cabem em 200
    assert usado(api, cartao) == pytest.approx(20) and api.conta(conta)["saldo"] == pytest.approx(820)
    with ThreadPoolExecutor(8) as fila:
        r = list(fila.map(lambda _: api.pedir("DELETE", f"/cartoes/{cartao}/pagamentos/{aceitos[0]}")[0], range(8)))
    assert sorted(r) == [200] + [404] * 7
    assert usado(api, cartao) == pytest.approx(50) and api.conta(conta)["saldo"] == pytest.approx(850)


# ----------------------------------------------------------------------- migração
def test_v1_banco_da_versao_2_ganha_a_tabela_sem_mudar_o_resto(pasta_banco):
    banco.inicializar()
    con = sqlite3.connect(banco.ARQUIVO_BANCO)
    con.executescript("DROP TABLE pagamentos_fatura; UPDATE configuracao SET valor = '2' WHERE chave = 'versao_esquema';")
    antes = list(con.iterdump())
    con.close()
    assert banco.inicializar() is False
    con = sqlite3.connect(banco.ARQUIVO_BANCO)
    assert con.execute("SELECT COUNT(*) FROM pagamentos_fatura").fetchone()[0] == 0
    # voltar é apagar a tabela nova: o que sobra é exatamente o banco de antes
    con.executescript("DROP TABLE pagamentos_fatura; UPDATE configuracao SET valor = '2' WHERE chave = 'versao_esquema';")
    assert sorted(con.iterdump()) == sorted(antes)
    con.close()


def test_v2_migracao_0003_sobe_e_desce_sem_mexer_nos_dados(url_v2):
    def foto():
        eng = create_engine(url_v2)
        with eng.connect() as c:
            tabelas = {t: sorted(map(str, c.execute(text(f"SELECT * FROM {t}")).all()))
                       for t in inspect(eng).get_table_names() if t not in ("alembic_version", "pagamentos_fatura")}
        tem = inspect(eng).has_table("pagamentos_fatura")
        eng.dispose()
        return tabelas, tem
    antes, tem = foto()
    assert tem and antes["transacoes"]
    voltar(url_v2, "0002")
    assert foto() == (antes, False)
    atualizar(url_v2)
    assert foto() == (antes, True)
