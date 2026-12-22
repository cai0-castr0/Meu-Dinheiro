"""Caixa preta: o servidor é tratado como desconhecido. Cada teste sobe o servidor de verdade
(v1, API v2 no modo local e API v2 no MODO=demo com visitante) e fala com ele só por HTTP,
como um navegador. As entradas vêm das técnicas clássicas de caixa preta:

- particionamento por equivalência: válido, inválido por tipo, por formato, por regra;
- análise de valor limite: logo abaixo, no limite e logo acima (centavos, R$ 1 bilhão,
  120/121 caracteres, anos 1900/2100, 29 de fevereiro, dia 0/1/31/32 do cartão);
- tabela de decisão: tipo × origem (receita/despesa × conta/cartão).
"""

import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

pytest.importorskip("fastapi")

from conftest import RAIZ


def _porta():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Cliente:
    def __init__(self, base):
        self.base, self.token = base, None

    def pedir(self, metodo, caminho, corpo=None):
        dados = None if corpo is None else json.dumps(corpo).encode()
        cab = {"Content-Type": "application/json"} if dados is not None else {}
        if self.token:
            cab["Authorization"] = "Bearer " + self.token
        req = urllib.request.Request(self.base + caminho, data=dados, method=metodo, headers=cab)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e:
            bruto = e.read()
            try:
                return e.code, json.loads(bruto or b"null")
            except ValueError:
                return e.code, bruto.decode("utf-8", "replace")


@pytest.fixture(scope="module", params=["v1", "v2", "v2-demo"])
def servidor(request):
    porta = _porta()
    script = "servidor_teste.py" if request.param == "v1" else "servidor_teste_v2.py"
    args = [sys.executable, str(RAIZ / "tests" / script), str(porta)] + (["--demo"] if request.param == "v2-demo" else [])
    proc = subprocess.Popen(args, cwd=RAIZ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert "pronto" in proc.stdout.readline()
    cliente = Cliente(f"http://127.0.0.1:{porta}/api")
    for _ in range(50):
        try:
            cliente.pedir("GET", "/estado")
            break
        except OSError:
            time.sleep(0.1)
    if request.param == "v2-demo":
        assert cliente.pedir("GET", "/estado")[0] == 401  # sem login, nada
        status, sessao = cliente.pedir("POST", "/auth/visitante", {})
        assert status == 200
        cliente.token = sessao["token"]
    cliente.versao = request.param
    yield cliente
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="module")
def ids(servidor):
    _, conta = servidor.pedir("POST", "/contas", {"nome": "Caixa preta", "saldo": 1000})
    _, cartao = servidor.pedir("POST", "/cartoes", {"nome": "Cartão caixa preta", "limiteTotal": 500, "limiteUsado": 0,
                                                     "fechamento": 5, "vencimento": 12})
    return {"conta": conta["id"], "cartao": cartao["id"]}


def _tx(servidor, ids, **campos):
    corpo = {"titulo": "Teste", "data": "2026-12-01", "categoria": "alimentacao", "tipo": "expense", "valor": 1,
             "origemTipo": "conta", "origemId": ids["conta"], **campos}
    if corpo["tipo"] == "income" and "categoria" not in campos:
        corpo["categoria"] = "salario"
    return servidor.pedir("POST", "/transacoes", corpo)


@pytest.mark.parametrize("valor, aceito", [
    (0, False), (-0.01, False), (0.001, False), (0.01, True), ("0,01", True), ("13,40", True), (1, True),
    (999_999_999.99, True), (1_000_000_000, True), (1_000_000_000.01, False), (10_000_000_000, False),
    ("abc", False), ("", False), (None, False), (True, False), ([1], False), ("1e3", True),
    ("nan", False), ("NaN", False), ("inf", False), ("-Infinity", False), ("1e400", False),
])
def test_valor_limites(servidor, ids, valor, aceito):
    status, resposta = _tx(servidor, ids, valor=valor, tipo="income", categoria="salario")
    assert (status == 200) is aceito, (valor, status, resposta)
    assert status == 200 or (400 <= status < 500 and resposta.get("erro"))


@pytest.mark.parametrize("valor", ["abc", "nan", "NaN", "inf", "-Infinity", True, [1], {"a": 1}])
def test_valor_que_nao_e_numero_tem_mensagem_clara(servidor, ids, valor):
    status, resposta = _tx(servidor, ids, valor=valor)
    assert status == 400 and resposta["erro"] == "O campo 'valor' precisa ser um número."


@pytest.mark.parametrize("titulo, aceito", [("", False), ("   ", False), ("A", True), ("x" * 120, True), ("x" * 121, False),
                                             ("Café ☕ 😀", True), ("'; DROP TABLE contas; --", True)])
def test_titulo_limites(servidor, ids, titulo, aceito):
    status, _ = _tx(servidor, ids, titulo=titulo)
    assert (status == 200) is aceito, titulo


@pytest.mark.parametrize("data, aceito", [
    ("1900-01-01", True), ("1899-12-31", False), ("2100-12-31", True), ("2101-01-01", False),
    ("2024-02-29", True), ("2026-02-29", False), ("2026-13-01", False), ("2026-12-32", False),
    ("01/12/2026", False), ("2026-1-1", False), ("", False), ("hoje", False),
    ("20261201", False), ("2026-W49-1", False), ("2026-12-01T10:00", False),  # formatos que o Python aceitaria
])
def test_data_limites(servidor, ids, data, aceito):
    status, _ = _tx(servidor, ids, data=data)
    assert (status == 200) is aceito, data


@pytest.mark.parametrize("tipo, origem, aceito", [
    ("income", "conta", True), ("expense", "conta", True), ("expense", "cartao", True), ("income", "cartao", False),
])
def test_tabela_de_decisao_tipo_e_origem(servidor, ids, tipo, origem, aceito):
    status, _ = _tx(servidor, ids, tipo=tipo, origemTipo=origem, origemId=ids[origem], valor=1,
                    categoria="salario" if tipo == "income" else "alimentacao")
    assert (status == 200) is aceito


@pytest.mark.parametrize("dia, aceito", [(0, False), (1, True), (31, True), (32, False)])
def test_dia_de_fechamento_e_vencimento(servidor, dia, aceito):
    for campo in ("fechamento", "vencimento"):
        corpo = {"nome": "Limites", "limiteTotal": 100, "limiteUsado": 0, "fechamento": 5, "vencimento": 12, campo: dia}
        status, _ = servidor.pedir("POST", "/cartoes", corpo)
        assert (status == 200) is aceito, (campo, dia, status)


@pytest.mark.parametrize("enviado, gravado", [("13,40", 13.4), ("0,005", 0.01), ("13,445", 13.45), ("1,005", 1.0), ("1,0051", 1.01)])
def test_arredondamento_de_fracao_de_centavo_igual_nos_tres(servidor, ids, enviado, gravado):
    """Mais de 2 casas: arredonda como o round() do Python sobre o número em ponto flutuante. Por isso
    1,005 vira 1,00 (1.005 é guardado como 1.00499...) e 13,445 vira 13,45. O painel só manda 2 casas;
    o teste fixa o comportamento, que é o mesmo na v1, na v2 e na demo."""
    status, nova = _tx(servidor, ids, valor=enviado)
    assert status == 200
    salva = next(t for t in servidor.pedir("GET", "/estado")[1]["transacoes"] if t["id"] == nova["id"])
    assert salva["valor"] == gravado


def test_saldo_acompanha_cada_lancamento(servidor, ids):
    def saldo():
        return next(c["saldo"] for c in servidor.pedir("GET", "/estado")[1]["contas"] if c["id"] == ids["conta"])
    inicio = saldo()
    _, a = _tx(servidor, ids, tipo="income", categoria="salario", valor="100,10")
    _, b = _tx(servidor, ids, valor="0,10")
    assert round(saldo() - inicio, 2) == 100.00
    assert servidor.pedir("DELETE", f"/transacoes/{a['id']}")[0] == 200
    assert servidor.pedir("DELETE", f"/transacoes/{b['id']}")[0] == 200
    assert saldo() == inicio
    assert servidor.pedir("DELETE", f"/transacoes/{b['id']}")[0] == 404  # apagar de novo não estorna de novo
    assert saldo() == inicio


def test_limite_do_cartao_no_limite_exato(servidor, ids):
    _, cartao = servidor.pedir("POST", "/cartoes", {"nome": "Exato", "limiteTotal": 100, "limiteUsado": 0,
                                                     "fechamento": 5, "vencimento": 12})
    ok = _tx(servidor, ids, origemTipo="cartao", origemId=cartao["id"], valor="99,99")
    assert ok[0] == 200
    assert _tx(servidor, ids, origemTipo="cartao", origemId=cartao["id"], valor="0,02")[0] == 400  # passaria 1 centavo
    assert _tx(servidor, ids, origemTipo="cartao", origemId=cartao["id"], valor="0,01")[0] == 200  # fecha no limite


def test_rotas_desconhecidas_e_metodos(servidor):
    assert servidor.pedir("GET", "/nao-existe")[0] == 404
    assert servidor.pedir("DELETE", "/contas/999999")[0] == 404
    assert servidor.pedir("PATCH", "/contas/1", {})[0] in (404, 405, 501)  # a v1 responde 501 (método não implementado)
    assert servidor.pedir("DELETE", "/contas/abc")[0] in (400, 404)
