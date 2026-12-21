"""Concorrência com threads (itens 1, 2 e 8 do relatório): nada some nem duplica."""
from concurrent.futures import ThreadPoolExecutor

import pytest

pytestmark = pytest.mark.lento


def _em_paralelo(funcao, vezes, threads=20):
    with ThreadPoolExecutor(threads) as pool:
        return list(pool.map(funcao, range(vezes)))


def test_receitas_simultaneas_somam_exato(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=0)
    status = _em_paralelo(lambda i: api.lancar(1.01, "conta", conta, tipo="income")[0], 150)
    assert status.count(200) == 150
    assert api.conta(conta)["saldo"] == pytest.approx(151.5)


def test_apagar_a_mesma_transacao_em_paralelo_estorna_uma_vez(api_vazia):
    """Item 1: estorno duplo."""
    api = api_vazia
    conta = api.nova_conta(saldo=1000)
    _, r = api.lancar(100, "conta", conta)
    status = _em_paralelo(lambda i: api.pedir("DELETE", f"/transacoes/{r['id']}")[0], 20)
    assert status.count(200) == 1 and status.count(404) == 19
    assert api.conta(conta)["saldo"] == pytest.approx(1000)


def test_cartao_nunca_passa_do_limite_em_paralelo(api_vazia):
    """Item 2: cobrança duplicada / limite estourado."""
    api = api_vazia
    cartao = api.novo_cartao(limite=1000)
    status = _em_paralelo(lambda i: api.lancar(30, "cartao", cartao)[0], 60)
    assert status.count(200) == 33
    assert api.cartao(cartao)["limiteUsado"] == pytest.approx(990)


def test_aportes_paralelos_nao_passam_do_alvo_nem_do_saldo(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=10_000)
    meta = api.nova_meta(alvo=500)
    _em_paralelo(lambda i: api.pedir("POST", f"/metas/{meta}/aportes", {"valor": 45, "contaId": conta}), 40)
    assert api.meta(meta)["valorAtual"] == pytest.approx(500)
    assert api.conta(conta)["saldo"] == pytest.approx(9500)


def test_leituras_e_escritas_misturadas_sem_database_is_locked(api_vazia):
    """Item 8: com WAL e BEGIN IMMEDIATE ninguém recebe 'database is locked' (que viraria 500)."""
    api = api_vazia
    conta = api.nova_conta(saldo=0)

    def tarefa(i):
        if i % 3 == 0:
            return api.pedir("GET", "/estado")[0]
        return api.lancar(1, "conta", conta, tipo="income")[0]

    status = _em_paralelo(tarefa, 240, threads=30)
    assert set(status) == {200}
    assert api.conta(conta)["saldo"] == pytest.approx(160)
