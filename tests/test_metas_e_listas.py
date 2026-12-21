"""Metas com aportes, compras planejadas e lista rápida."""
import pytest


def test_aporte_sai_da_conta_e_entra_na_meta(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=1000)
    meta = api.nova_meta(alvo=500)
    assert api.ok("POST", f"/metas/{meta}/aportes", {"valor": 200, "contaId": conta})["aplicado"] == 200
    assert api.conta(conta)["saldo"] == pytest.approx(800)
    m = api.meta(meta)
    assert m["valorAtual"] == pytest.approx(200)
    assert [a["valor"] for a in m["aportes"]] == [200]


def test_aporte_nao_passa_do_alvo(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=1000)
    meta = api.nova_meta(alvo=300, atual=100)
    assert api.ok("POST", f"/metas/{meta}/aportes", {"valor": 999, "contaId": conta})["aplicado"] == 200
    status, r = api.pedir("POST", f"/metas/{meta}/aportes", {"valor": 1, "contaId": conta})
    assert status == 400 and "atingida" in r["erro"]


def test_aporte_sem_saldo_e_recusado(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=5)
    meta = api.nova_meta(alvo=100)
    status, r = api.pedir("POST", f"/metas/{meta}/aportes", {"valor": 6, "contaId": conta})
    assert status == 400 and "Saldo insuficiente" in r["erro"]
    assert api.conta(conta)["saldo"] == pytest.approx(5)


def test_valor_inicial_vira_primeiro_aporte(api_vazia):
    api = api_vazia
    meta = api.nova_meta(alvo=1000, atual=150)
    m = api.meta(meta)
    assert m["valorAtual"] == pytest.approx(150)
    assert sum(a["valor"] for a in m["aportes"]) == pytest.approx(150)


def test_alvo_abaixo_do_guardado_e_recusado(api_vazia):
    api = api_vazia
    meta = api.nova_meta(alvo=1000, atual=400)
    assert api.pedir("PUT", f"/metas/{meta}", {"titulo": "Meta", "valorAlvo": 399})[0] == 400


def test_apagar_meta_devolve_so_o_que_saiu_das_contas(api_vazia):
    api = api_vazia
    a, b = api.nova_conta("A", 1000), api.nova_conta("B", 1000)
    meta = api.nova_meta(alvo=1000, atual=50)
    api.ok("POST", f"/metas/{meta}/aportes", {"valor": 100, "contaId": a})
    api.ok("POST", f"/metas/{meta}/aportes", {"valor": 30, "contaId": b})
    assert api.ok("DELETE", f"/metas/{meta}", {"confirmar": True})["devolvido"] == pytest.approx(130)
    assert (api.conta(a)["saldo"], api.conta(b)["saldo"]) == (pytest.approx(1000), pytest.approx(1000))


@pytest.mark.pendente_v1("item 11: apagar meta com aportes pede confirmação")
def test_apagar_meta_com_aportes_pede_confirmacao(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=100)
    meta = api.nova_meta(alvo=500)
    api.ok("POST", f"/metas/{meta}/aportes", {"valor": 50, "contaId": conta})
    assert api.pedir("DELETE", f"/metas/{meta}")[0] == 409
    assert api.pedir("DELETE", f"/metas/{meta}", {"confirmar": True})[0] == 200


def test_compras_planejadas(api_vazia):
    api = api_vazia
    id_ = api.ok("POST", "/compras-planejadas", {"nome": "Bicicleta", "categoria": "lazer", "valorEstimado": "1200,00",
                                                 "prioridade": "Alta"})["id"]
    api.ok("POST", f"/compras-planejadas/{id_}/alternar")
    item = api.estado()["comprasPlanejadas"][0]
    assert item["comprado"] is True and item["valorEstimado"] == pytest.approx(1200) and item["dataDesejada"] is None
    api.ok("DELETE", f"/compras-planejadas/{id_}")
    assert api.estado()["comprasPlanejadas"] == []


def test_lista_rapida_finaliza_so_os_marcados(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=100)
    ids = [api.ok("POST", "/compras-rapidas", {"nome": n})["id"] for n in "ABC"]
    api.ok("PUT", f"/compras-rapidas/{ids[0]}", {"valorReal": "10,50", "marcado": True})
    api.ok("PUT", f"/compras-rapidas/{ids[1]}", {"valorReal": 4.5, "marcado": True})
    api.ok("PUT", f"/compras-rapidas/{ids[2]}", {"valorReal": 99})
    total = api.ok("POST", "/compras-rapidas/finalizar", {"origemTipo": "conta", "origemId": conta, "categoria": "alimentacao"})
    assert total["total"] == pytest.approx(15)
    assert api.conta(conta)["saldo"] == pytest.approx(85)
    assert [i["id"] for i in api.estado()["comprasRapidas"]] == [ids[2]]
