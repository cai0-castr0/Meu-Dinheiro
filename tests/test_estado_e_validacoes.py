"""GET /api/estado e validação das entradas (itens 3, 4, 9, 10, 17 e 18 do relatório)."""
import pytest


def test_estado_tem_todas_as_partes(api):
    estado = api.estado()
    for chave in ("contas", "cartoes", "categorias", "transacoes", "metas", "comprasPlanejadas", "comprasRapidas",
                  "precisaMigrarLocalStorage", "sincronizacao"):
        assert chave in estado
    assert estado["contas"] and estado["transacoes"], "o primeiro uso grava os dados de exemplo"
    assert all(c["key"] and c["label"] for c in estado["categorias"])
    assert {t["origemTipo"] for t in estado["transacoes"]} <= {"conta", "cartao"}


def test_estado_ordena_transacoes_por_data(api):
    datas = [t["data"] for t in api.estado()["transacoes"]]
    assert datas == sorted(datas)


def test_meta_valor_atual_igual_soma_dos_aportes_apos_operacoes(api_vazia):
    api = api_vazia
    conta = api.nova_conta(saldo=5000)
    meta = api.nova_meta(alvo=3000, atual=100)
    for v in (10.1, 20.2, 30.3):
        api.ok("POST", f"/metas/{meta}/aportes", {"valor": v, "contaId": conta})
    m = api.meta(meta)
    assert m["valorAtual"] == pytest.approx(sum(a["valor"] for a in m["aportes"]))


BASE = {"titulo": "Teste", "valor": 10, "data": "2026-12-01", "categoria": "alimentacao", "tipo": "expense",
        "origemTipo": "conta"}

INVALIDOS = [
    {"valor": 0}, {"valor": -5}, {"valor": "abc"}, {"valor": True}, {"valor": 1e10}, {"valor": "nan"},
    {"valor": "Infinity"}, {"valor": "1e309"}, {"valor": None}, {"valor": [1]},
    {"data": None}, {"data": ""}, {"data": "2026-02-30"}, {"data": "21/12/2026"}, {"data": "1800-01-01"},
    {"data": "2026-12-01T10:00"}, {"titulo": "   "}, {"titulo": "x" * 121}, {"titulo": {"a": 1}},
    {"categoria": "salario"}, {"categoria": "nao_existe"}, {"tipo": "pix"}, {"origemTipo": "boleto"},
    {"origemId": 999999}, {"origemId": "1; DROP TABLE contas"},
]


@pytest.mark.parametrize("campos", INVALIDOS, ids=lambda c: "-".join(f"{k}={str(v)[:12]}" for k, v in c.items()))
def test_transacao_invalida_e_recusada_sem_mudar_nada(api_vazia, campos):
    api = api_vazia
    conta = api.nova_conta(saldo=100)
    antes = api.estado()
    status, r = api.pedir("POST", "/transacoes", {**BASE, "origemId": conta, **campos})
    assert status == 400, r
    assert "erro" in r and r["erro"]
    depois = api.estado()
    assert (depois["transacoes"], depois["contas"]) == (antes["transacoes"], antes["contas"])


@pytest.mark.parametrize("corpo", [{"nome": "", "saldo": 1}, {"nome": "x", "saldo": "NaN"}, {"nome": "x", "saldo": 2e9},
                                   {"nome": "x" * 121, "saldo": 1}, {"nome": "x"}])
def test_conta_invalida(api_vazia, corpo):
    assert api_vazia.pedir("POST", "/contas", corpo)[0] == 400


def test_injecao_sql_vira_texto(api_vazia):
    api = api_vazia
    nome = "x'); DROP TABLE contas; --"
    conta = api.nova_conta(nome=nome)
    assert api.conta(conta)["nome"] == nome


def test_rota_inexistente_e_id_enorme(api_vazia):
    assert api_vazia.pedir("GET", "/nao-existe")[0] == 404
    assert api_vazia.pedir("DELETE", "/contas/99999999999999999999")[0] == 404


@pytest.mark.parametrize("metodo,caminho", [("GET", "/exportar"), ("GET", "/backup"), ("POST", "/importar"), ("GET", "/dump")])
def test_nao_existe_exportacao_nem_importacao(api_vazia, metodo, caminho):
    """Regra do Caio: ninguém baixa nem sobe os dados em JSON/SQL pelo painel."""
    assert api_vazia.pedir(metodo, caminho)[0] == 404
