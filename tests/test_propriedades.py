"""Testes baseados em propriedades (Hypothesis): em vez de exemplos escolhidos à mão, o
Hypothesis gera centenas de entradas, inclusive as estranhas, e procura um contraexemplo.

- Caixa branca: as funções de dinheiro (centavos) e de validação obedecem às regras para
  qualquer valor, não só para os casos que pensamos.
- Fuzzing das rotas (v1 e v2): qualquer corpo, válido ou não, nunca derruba o servidor (500),
  um pedido recusado nunca muda o banco, e um aceito muda o saldo exatamente pelo valor.
"""

import copy
import json
import math
import os
from decimal import Decimal

import pytest

hypothesis = pytest.importorskip("hypothesis")
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from api.dinheiro import brl, para_centavos, para_reais

# valores em reais com até 2 casas, dentro do limite de R$ 1 bilhão
reais_2_casas = st.decimals(min_value=Decimal("-1000000000"), max_value=Decimal("1000000000"), places=2,
                            allow_nan=False, allow_infinity=False)


@given(reais_2_casas)
def test_centavos_ida_e_volta(valor):
    centavos = para_centavos(valor)
    assert isinstance(centavos, int)
    assert Decimal(centavos) / 100 == valor
    assert para_reais(centavos) == pytest.approx(float(valor), abs=1e-9)
    assert para_centavos(str(valor)) == centavos == para_centavos(float(valor))


def test_centavos_meio_centavo_arredonda_para_cima():
    # 0.285 em ponto flutuante é 0.28499999...; passar por texto evita perder o meio centavo
    assert para_centavos(0.285) == para_centavos("0.285") == 29
    assert para_centavos(-0.285) == -29 and para_centavos(1.005) == 101


@given(reais_2_casas, reais_2_casas)
def test_centavos_somam_sem_erro_de_ponto_flutuante(a, b):
    assert para_centavos(a) + para_centavos(b) == para_centavos(a + b)


@given(st.integers(min_value=-10**14, max_value=10**14))
def test_brl_formata_e_volta(centavos):
    texto = brl(centavos)
    assert texto.startswith("-R$ " if centavos < 0 else "R$ ")
    numero = texto.split("R$ ")[1].replace(".", "").replace(",", ".")
    assert round(Decimal(numero) * 100) == abs(centavos)


# ------------------------------------------------------------------ fuzzing das rotas
qualquer_valor = st.one_of(
    st.none(), st.booleans(), st.integers(min_value=-10**12, max_value=10**12),
    st.floats(allow_nan=True, allow_infinity=True), reais_2_casas.map(str),
    reais_2_casas.map(lambda d: str(d).replace(".", ",")), st.text(max_size=30),
    st.lists(st.integers(), max_size=2), st.dictionaries(st.text(max_size=3), st.integers(), max_size=2),
)
datas = st.one_of(st.dates().map(str), st.text(max_size=12), st.none(), st.integers())
corpo_transacao = st.fixed_dictionaries({
    "titulo": st.one_of(st.text(max_size=130), st.none(), st.integers()),
    "data": datas,
    "categoria": st.sampled_from(["alimentacao", "salario", "moradia", "nao_existe", "", None]),
    "tipo": st.sampled_from(["income", "expense", "transfer", "", None]),
    "valor": qualquer_valor,
    "origemTipo": st.sampled_from(["conta", "cartao", "nada", None]),
    "origemId": st.one_of(st.integers(min_value=-2, max_value=6), st.text(max_size=3), st.none()),
})
ROTAS = [("POST", "/transacoes"), ("POST", "/contas"), ("POST", "/cartoes"), ("POST", "/metas"),
         ("POST", "/compras-planejadas"), ("POST", "/compras-rapidas")]
qualquer_corpo = st.dictionaries(
    st.sampled_from(["nome", "saldo", "titulo", "valor", "valorAlvo", "valorAtual", "limiteTotal", "limiteUsado",
                     "fechamento", "vencimento", "prioridade", "data", "dataLimite", "quantidade", "categoria"]),
    qualquer_valor, max_size=8)

AJUSTES = settings(max_examples=int(os.environ.get("MD_FUZZ_EXEMPLOS", "120")), deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])


def _pedir(api, metodo, caminho, corpo):
    """Como o navegador mandaria. Na v2 o corpo vai como texto JSON, para NaN e Infinity chegarem
    ao servidor como os tokens `NaN`/`Infinity` (o TestClient se recusa a codificá-los)."""
    if api.versao == "v1":
        return api.pedir(metodo, caminho, corpo)
    r = api.cliente.request(metodo, "/api" + caminho, content=json.dumps(corpo, allow_nan=True),
                            headers={"Content-Type": "application/json"})
    return r.status_code, r.json()


def _sem_volateis(estado):
    e = copy.deepcopy(estado)
    e.pop("sincronizacao", None)
    return e


@AJUSTES
@given(corpo=corpo_transacao)
def test_fuzz_transacao_nunca_quebra_e_mexe_no_saldo_certo(api, corpo):
    antes = api.estado()
    status, resposta = _pedir(api, "POST", "/transacoes", corpo)
    assert status < 500, (corpo, status, resposta)
    depois = api.estado()
    if status != 200:
        assert "erro" in resposta
        assert _sem_volateis(depois) == _sem_volateis(antes), "pedido recusado mudou o banco"
        return
    assert len(depois["transacoes"]) == len(antes["transacoes"]) + 1
    nova = next(t for t in depois["transacoes"] if t["id"] == resposta["id"])
    assert nova["valor"] > 0 and math.isfinite(nova["valor"]) and nova["tipo"] in ("income", "expense")
    if nova.get("origemTipo", corpo["origemTipo"]) == "conta":
        id_ = int(corpo["origemId"])
        s0 = next(c["saldo"] for c in antes["contas"] if c["id"] == id_)
        s1 = next(c["saldo"] for c in depois["contas"] if c["id"] == id_)
        sinal = 1 if nova["tipo"] == "income" else -1
        assert para_centavos(s1) - para_centavos(s0) == sinal * para_centavos(nova["valor"])


@AJUSTES
@given(rota=st.sampled_from(ROTAS), corpo=st.one_of(qualquer_corpo, st.none(), st.lists(st.integers(), max_size=2)))
def test_fuzz_todas_as_rotas_de_cadastro(api, rota, corpo):
    if api.versao == "v1" and not isinstance(corpo, dict):
        return  # na v1 quem recusa corpo que não é objeto é a camada HTTP (test_servidor.py cobre), antes das rotas
    antes = api.estado()
    status, resposta = _pedir(api, *rota, corpo)
    assert status < 500, (rota, corpo, status, resposta)
    if status != 200:
        assert isinstance(resposta, dict) and resposta.get("erro"), resposta
        assert _sem_volateis(api.estado()) == _sem_volateis(antes)
