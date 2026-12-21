"""Limite usado dos cartões."""
import pytest


def test_compra_no_cartao_usa_limite_e_estorna(api_vazia):
    api = api_vazia
    cartao = api.novo_cartao(limite=1000)
    _, r = api.lancar(300, "cartao", cartao)
    assert api.cartao(cartao)["limiteUsado"] == pytest.approx(300)
    api.ok("DELETE", f"/transacoes/{r['id']}")
    assert api.cartao(cartao)["limiteUsado"] == pytest.approx(0)


def test_compra_acima_do_limite_e_recusada_sem_mudar_nada(api_vazia):
    api = api_vazia
    cartao = api.novo_cartao(limite=500, usado=450)
    status, r = api.lancar(50.01, "cartao", cartao)
    assert status == 400 and "Limite insuficiente" in r["erro"]
    assert api.cartao(cartao)["limiteUsado"] == pytest.approx(450)
    assert api.estado()["transacoes"] == []


def test_compra_exatamente_no_limite(api_vazia):
    api = api_vazia
    cartao = api.novo_cartao(limite=500, usado=450)
    assert api.lancar(50, "cartao", cartao)[0] == 200


def test_receita_nao_entra_no_cartao(api_vazia):
    api = api_vazia
    cartao = api.novo_cartao()
    status, r = api.lancar(10, "cartao", cartao, tipo="income")
    assert status == 400 and "Receitas" in r["erro"]


def test_limite_usado_maior_que_total_e_recusado(api_vazia):
    status, _ = api_vazia.pedir("POST", "/cartoes", {"nome": "X", "limiteTotal": 100, "limiteUsado": 101})
    assert status == 400


@pytest.mark.parametrize("campo,valor", [("fechamento", 0), ("fechamento", 32), ("vencimento", 40)])
def test_dias_do_cartao(api_vazia, campo, valor):
    corpo = {"nome": "X", "limiteTotal": 100, "fechamento": 5, "vencimento": 10, campo: valor}
    assert api_vazia.pedir("POST", "/cartoes", corpo)[0] == 400


def test_cartao_com_transacoes_nao_pode_ser_apagado(api_vazia):
    api = api_vazia
    cartao = api.novo_cartao()
    api.lancar(10, "cartao", cartao)
    assert api.pedir("DELETE", f"/cartoes/{cartao}")[0] == 409


@pytest.mark.xfail(reason="achado da Fase 1: não existe pagamento de fatura; apagar compra de fatura já "
                          "'zerada' à mão deixa o limite usado negativo (Fase 4, regras de negócio)")
def test_apagar_compra_antiga_nao_deixa_limite_negativo(api_vazia):
    api = api_vazia
    cartao = api.novo_cartao(limite=1000)
    _, r = api.lancar(200, "cartao", cartao, data="2026-10-01")
    # a pessoa pagou a fatura e, sem rota de pagamento, zerou o limite usado editando o cartão
    api.ok("PUT", f"/cartoes/{cartao}", {"nome": "Cartão teste", "limiteTotal": 1000, "limiteUsado": 0,
                                         "fechamento": 5, "vencimento": 12})
    api.ok("DELETE", f"/transacoes/{r['id']}")
    assert api.cartao(cartao)["limiteUsado"] >= 0
