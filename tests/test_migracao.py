"""Rota única de migração do localStorage antigo (item 16 do relatório)."""
import pytest

ANTIGO = {
    "contas": [{"id": 1, "nome": "Conta antiga", "saldo": 300}],
    "cartoes": [{"id": 1, "nome": "Cartão antigo", "limiteTotal": 1000, "limiteUsado": 100}],
    "transacoes": [
        {"id": 1, "titulo": "Mercado", "data": "2026-01-05", "categoria": "alimentacao", "tipo": "expense",
         "valor": 50, "origemTipo": "conta", "origemId": 1},
        {"id": 2, "titulo": "De conta apagada", "data": "2026-01-06", "categoria": "lazer", "tipo": "expense",
         "valor": 10, "origemTipo": "conta", "origemId": 99},
    ],
    "metas": [{"id": 1, "titulo": "Viagem", "valorAlvo": 1000, "valorAtual": 200,
               "aportes": [{"data": "2026-01-10", "valor": 200}]}],
}


def test_migracao_troca_os_dados_uma_vez(api):
    assert api.estado()["precisaMigrarLocalStorage"] is True
    assert api.ok("POST", "/migracao/localstorage", ANTIGO)["ignoradas"] == 1
    estado = api.estado()
    assert [c["nome"] for c in estado["contas"]] == ["Conta antiga"]
    assert [t["titulo"] for t in estado["transacoes"]] == ["Mercado"]
    assert estado["precisaMigrarLocalStorage"] is False
    status, r = api.pedir("POST", "/migracao/localstorage", ANTIGO)
    assert status == 409


@pytest.mark.parametrize("corpo", [{}, {"contas": []}, {"contas": "x"}, {"transacoes": [{"id": 1}]}])
def test_migracao_vazia_nao_apaga_nada(api, corpo):
    antes = api.estado()
    assert api.pedir("POST", "/migracao/localstorage", corpo)[0] == 400
    assert api.estado()["contas"] == antes["contas"]
    assert api.estado()["precisaMigrarLocalStorage"] is True


def test_migracao_malformada_desfaz_tudo(api):
    """Se algo no meio quebrar, nada do que foi apagado se perde (transação única)."""
    antes = api.estado()
    ruim = {**ANTIGO, "transacoes": [{"id": 1, "origemTipo": "conta", "origemId": 1}]}  # sem título, data...
    status, _ = api.pedir("POST", "/migracao/localstorage", ruim)
    assert status in (400, 409)
    assert api.estado()["contas"] == antes["contas"]


def test_marcar_sem_migracao_fecha_a_rota(api):
    api.ok("POST", "/migracao/nada")
    assert api.pedir("POST", "/migracao/localstorage", ANTIGO)[0] == 409


@pytest.mark.xfail(reason="item 12: a migração aceita valorAtual diferente da soma dos aportes (Fase 4 recalcula)")
def test_migracao_recalcula_meta_pelos_aportes(api):
    dados = {**ANTIGO, "metas": [{**ANTIGO["metas"][0], "valorAtual": 900}]}
    api.ok("POST", "/migracao/localstorage", dados)
    meta = api.estado()["metas"][0]
    assert meta["valorAtual"] == pytest.approx(sum(a["valor"] for a in meta["aportes"]))
