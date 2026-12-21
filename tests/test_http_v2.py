"""Proteções HTTP da API v2 (as mesmas da v1 em test_servidor.py): itens 7, 19, 20 e 21."""
import json

import pytest


@pytest.mark.parametrize("caminho", ["/dados/meu-dinheiro.db", "/backend/banco.py", "/servidor.py", "/api/../servidor.py",
                                     "/js/../backend/banco.py", "/js/%2e%2e/backend/banco.py", "/css/..%2f..%2fservidor.py",
                                     "/js/%00", "/README.md", "/.git/config", "/js/", "/tests/conftest.py", "/.env",
                                     "/alembic.ini", "/api/config.py"])
def test_arquivos_privados(cliente_v2, caminho):
    assert cliente_v2.get(caminho).status_code == 404


@pytest.mark.parametrize("caminho", ["/", "/index.html", "/js/app.jsx", "/js/data/demo.js", "/css/styles.css", "/docs", "/openapi.json"])
def test_site_e_documentacao(cliente_v2, caminho):
    r = cliente_v2.get(caminho)
    assert r.status_code == 200
    assert r.headers["x-content-type-options"] == "nosniff"


def test_jsx_vai_como_javascript(cliente_v2):
    assert cliente_v2.get("/js/app.jsx").headers["content-type"].startswith("text/javascript")


def test_host_e_origem(cliente_v2):
    assert cliente_v2.get("/api/estado", headers={"Host": "evil.com"}).status_code == 421
    assert cliente_v2.get("/", headers={"Host": "meudinheiro.evil.com:8080"}).status_code == 421
    corpo = {"nome": "x", "saldo": 1}
    assert cliente_v2.post("/api/contas", json=corpo, headers={"Origin": "https://evil.com"}).status_code == 403
    assert cliente_v2.post("/api/contas", json=corpo, headers={"Origin": "null"}).status_code == 403
    assert cliente_v2.post("/api/contas", json=corpo, headers={"Origin": "http://localhost"}).status_code == 200
    r = cliente_v2.post("/api/contas", json=corpo, headers={"Host": "localhost:8080", "Origin": "http://localhost:8080"})
    assert r.status_code == 200


@pytest.mark.parametrize("bruto,tipo,status", [
    (b'{"nome":"x","saldo":1}', "text/plain", 415),
    (b"{nao e json", "application/json", 400),
    (b'{"nome":"x","saldo":NaN}', "application/json", 400),
    (b'{"nome":"x","saldo":Infinity}', "application/json", 400),
    (b"[1,2]", "application/json", 400),
    (b"\xff\xfe", "application/json", 400),
])
def test_corpo_invalido(cliente_v2, bruto, tipo, status):
    r = cliente_v2.post("/api/contas", content=bruto, headers={"Content-Type": tipo})
    assert r.status_code == status
    assert "erro" in r.json()


def test_corpo_grande_demais(cliente_v2):
    grande = json.dumps({"nome": "x" * 1_100_000}).encode()
    r = cliente_v2.post("/api/contas", content=grande, headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_corpo_grande_sem_content_length(cliente_v2):
    def pedacos():
        for _ in range(12):
            yield b" " * 100_000
    r = cliente_v2.post("/api/contas", content=pedacos(), headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_rotas_e_metodos(cliente_v2):
    assert cliente_v2.get("/api/nao-existe").json() == {"erro": "Rota não encontrada."}
    assert cliente_v2.post("/api/estado", json={}).status_code == 405
    assert cliente_v2.delete("/api/contas/99999999999999999999").status_code == 404


def test_openapi_documenta_as_rotas(cliente_v2):
    rotas = cliente_v2.get("/openapi.json").json()["paths"]
    for caminho in ("/api/estado", "/api/transacoes", "/api/metas/{id_}/aportes", "/api/compras-rapidas/finalizar"):
        assert caminho in rotas
    assert "TransacaoEntrada" in json.dumps(cliente_v2.get("/openapi.json").json()["components"])
