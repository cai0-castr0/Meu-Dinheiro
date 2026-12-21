"""Gravação da sincronização com os bancos (Pluggy) nas duas versões, com dados prontos
no lugar da Pluggy (a busca de verdade é testada em test_servidor.py, com uma Pluggy falsa)."""
import pytest

from backend import rotas
from conftest import ApiV1

COLETADO = {
    "contas": [{"externoId": "c-1", "nome": "Banco Exemplo · Conta corrente", "saldo": 1500.25}],
    "cartoes": [{"externoId": "k-1", "nome": "Banco Exemplo · Cartão", "limiteTotal": 3000, "limiteUsado": 420.5,
                 "fechamento": 3, "vencimento": 10}],
    "transacoes": [
        {"externoId": "t-1", "titulo": "Salário", "data": "2026-12-05", "tipo": "income", "valor": 5000,
         "origem": "conta", "externoOrigem": "c-1", "categoriaPluggy": "Salary", "categoriaPluggyId": "01010000"},
        {"externoId": "t-2", "titulo": "Mercado", "data": "2026-12-06", "tipo": "expense", "valor": 230.1,
         "origem": "cartao", "externoOrigem": "k-1", "categoriaPluggy": "Groceries", "categoriaPluggyId": "10000000"},
        {"externoId": "t-3", "titulo": "Pagamento de fatura", "data": "2026-12-10", "tipo": "expense", "valor": 400,
         "origem": "conta", "externoOrigem": "c-1", "categoriaPluggy": "Credit card payment", "categoriaPluggyId": "05100000"},
        {"externoId": "t-4", "titulo": "Sem origem", "data": "2026-12-10", "tipo": "expense", "valor": 1,
         "origem": "conta", "externoOrigem": "nao-existe"},
    ],
    "avisos": ["Um aviso de teste"],
}


@pytest.fixture
def api_sinc(api_vazia, monkeypatch):
    if isinstance(api_vazia, ApiV1):
        monkeypatch.setitem(rotas.PREPAROS, "/api/sincronizar", lambda corpo: COLETADO)
    else:
        monkeypatch.setattr(api_vazia.cliente.app.state, "buscar_nos_bancos", lambda corpo, u=None: COLETADO)
    return api_vazia


def test_primeira_sincronizacao_cria_contas_cartoes_e_transacoes(api_sinc):
    r = api_sinc.ok("POST", "/sincronizar", {})
    assert (r["novas"], r["contas"], r["cartoes"]) == (2, 1, 1)
    estado = api_sinc.estado()
    assert estado["contas"][0]["saldo"] == pytest.approx(1500.25) and estado["contas"][0]["sincronizada"]
    assert estado["cartoes"][0]["limiteUsado"] == pytest.approx(420.5)
    categorias = {t["titulo"]: t["categoria"] for t in estado["transacoes"]}
    assert categorias == {"Salário": "salario", "Mercado": "alimentacao"}  # pagamento de fatura fica de fora
    assert estado["sincronizacao"]["ultima"]["novas"] == 2
    assert estado["sincronizacao"]["ultima"]["avisos"] == ["Um aviso de teste"]


def test_segunda_vez_nao_duplica_e_nao_mexe_no_saldo(api_sinc):
    api_sinc.ok("POST", "/sincronizar", {})
    assert api_sinc.ok("POST", "/sincronizar", {})["novas"] == 0
    estado = api_sinc.estado()
    assert len(estado["transacoes"]) == 2
    assert estado["contas"][0]["saldo"] == pytest.approx(1500.25)  # o saldo é o do banco, sem somar as transações


def test_apagada_nao_volta_e_vinda_do_banco_so_muda_titulo_e_categoria(api_sinc):
    api_sinc.ok("POST", "/sincronizar", {})
    estado = api_sinc.estado()
    mercado = next(t for t in estado["transacoes"] if t["titulo"] == "Mercado")
    status, r = api_sinc.pedir("PUT", f"/transacoes/{mercado['id']}", {**mercado, "valor": 1})
    assert status == 400 and "só pode mudar título e categoria" in r["erro"]
    api_sinc.ok("PUT", f"/transacoes/{mercado['id']}", {**mercado, "titulo": "Feira", "categoria": "compras"})
    api_sinc.ok("DELETE", f"/transacoes/{mercado['id']}")
    assert api_sinc.cartao(estado["cartoes"][0]["id"])["limiteUsado"] == pytest.approx(420.5)  # não estorna
    assert api_sinc.ok("POST", "/sincronizar", {})["novas"] == 0
    assert [t["titulo"] for t in api_sinc.estado()["transacoes"]] == ["Salário"]
