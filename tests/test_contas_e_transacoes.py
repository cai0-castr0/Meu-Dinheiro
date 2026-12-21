"""Saldo das contas, estorno ao apagar e edição de transações (comportamento atual)."""
import pytest


def test_receita_e_despesa_mexem_no_saldo(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=1000)
    assert api.lancar(250.5, "conta", conta, tipo="income")[0] == 200
    assert api.lancar(100.25, "conta", conta)[0] == 200
    assert api.conta(conta)["saldo"] == pytest.approx(1150.25)


def test_apagar_transacao_estorna(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=500)
    _, r = api.lancar(120, "conta", conta)
    assert api.conta(conta)["saldo"] == pytest.approx(380)
    api.ok("DELETE", f"/transacoes/{r['id']}")
    assert api.conta(conta)["saldo"] == pytest.approx(500)
    assert api.pedir("DELETE", f"/transacoes/{r['id']}")[0] == 404  # apagar de novo não estorna de novo
    assert api.conta(conta)["saldo"] == pytest.approx(500)


def test_editar_valor_e_tipo_recalcula(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=100)
    _, r = api.lancar(40, "conta", conta)
    corpo = {"titulo": "Virou receita", "data": "2026-12-02", "categoria": "freelance", "tipo": "income",
             "valor": 70, "origemTipo": "conta", "origemId": conta}
    api.ok("PUT", f"/transacoes/{r['id']}", corpo)
    assert api.conta(conta)["saldo"] == pytest.approx(170)


def test_mover_transacao_entre_contas(api_vazia):
    api = api_vazia
    a, b = api.nova_conta("A", 100), api.nova_conta("B", 100)
    _, r = api.lancar(30, "conta", a)
    corpo = {"titulo": "Mudou", "data": "2026-12-02", "categoria": "lazer", "tipo": "expense",
             "valor": 30, "origemTipo": "conta", "origemId": b}
    api.ok("PUT", f"/transacoes/{r['id']}", corpo)
    assert (api.conta(a)["saldo"], api.conta(b)["saldo"]) == (pytest.approx(100), pytest.approx(70))


def test_centavos_nao_acumulam_erro(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=0)
    for _ in range(100):
        api.lancar(0.1, "conta", conta, tipo="income")
    assert api.conta(conta)["saldo"] == 10.0  # exatamente, graças ao round(..., 2) a cada passo


def test_virgula_como_separador(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo="1.000,50".replace(".", ""))
    assert api.conta(conta)["saldo"] == pytest.approx(1000.5)


def test_conta_com_transacoes_nao_pode_ser_apagada(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=10)
    api.lancar(1, "conta", conta)
    status, r = api.pedir("DELETE", f"/contas/{conta}")
    assert status == 409 and "transações" in r["erro"]


def test_despesa_pode_deixar_saldo_negativo(api_vazia):
    """Comportamento atual: despesa em conta não é bloqueada por falta de saldo (o painel mostra em vermelho)."""
    api = api_vazia
    conta = api.nova_conta(saldo=10)
    assert api.lancar(25, "conta", conta)[0] == 200
    assert api.conta(conta)["saldo"] == pytest.approx(-15)


@pytest.mark.xfail(reason="item 13 / D5: saldo inicial ainda não é separado das transações (Fase 4)")
def test_editar_saldo_inicial_preserva_transacoes(api_vazia):
    api = api_vazia
    conta = api.ok("POST", "/contas", {"nome": "Inicial", "saldoInicial": 100})["id"]
    api.lancar(50, "conta", conta, tipo="income")
    api.ok("PUT", f"/contas/{conta}", {"nome": "Inicial", "saldoInicial": 200})
    assert api.conta(conta)["saldo"] == pytest.approx(250)
