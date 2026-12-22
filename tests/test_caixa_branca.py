"""Caixa branca: testes escritos olhando o código, para os caminhos que os testes de
comportamento não percorriam (relatório de cobertura por ramo). Cobrem a configuração
(api/config.py), a linha de comando da v2 (api/__main__.py) e o middleware HTTP
(api/seguranca.py)."""

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest

pytest.importorskip("fastapi")

from conftest import RAIZ

from api import config as cfg

SEGREDO_BOM = "s" * 40


# ------------------------------------------------------------------ api/config.py
def test_env_le_comentarios_aspas_e_nao_sobrescreve(tmp_path, monkeypatch):
    arquivo = tmp_path / ".env"
    arquivo.write_text("# comentário\n\nMD_T_A=um\nMD_T_B = \"dois\"\nMD_T_C='tres'\nsem_igual\nMD_T_D=ja=tinha\n", encoding="utf-8")
    monkeypatch.setenv("MD_T_A", "do ambiente")
    for k in ("MD_T_B", "MD_T_C", "MD_T_D"):
        monkeypatch.delenv(k, raising=False)
    cfg.carregar_env(arquivo)
    assert os.environ["MD_T_A"] == "do ambiente"  # o ambiente ganha do .env
    assert (os.environ["MD_T_B"], os.environ["MD_T_C"], os.environ["MD_T_D"]) == ("dois", "tres", "ja=tinha")
    cfg.carregar_env(tmp_path / "nao-existe")  # sem .env: nada acontece


@pytest.fixture
def ambiente(monkeypatch):
    monkeypatch.setattr(cfg, "carregar_env", lambda *a: None)  # nunca lê o .env de quem roda o teste
    for k in list(os.environ):
        if k in ("DATABASE_URL", "MODO", "HOSTS_PERMITIDOS", "JWT_SEGREDO", "CORS_ORIGENS", "CONFIAR_PROXY") or k.endswith(
                ("_MINUTOS", "_HORAS", "_POR_MINUTO", "_POR_HORA", "LIMITE_VISITANTES")):
            monkeypatch.delenv(k)
    return monkeypatch


def test_config_padrao_e_local_no_banco_de_dados(ambiente):
    c = cfg.Config.do_ambiente()
    assert c.modo == "local" and not c.demo
    assert c.url_banco == f"sqlite:///{cfg.BANCO_PADRAO}" and c.hosts_permitidos == cfg.HOSTS_LOCAIS
    assert c.cors_origens == () and c.confiar_proxy is False


def test_config_demo_le_todas_as_variaveis(ambiente):
    for k, v in {"MODO": " Demo ", "JWT_SEGREDO": SEGREDO_BOM, "DATABASE_URL": "sqlite:////tmp/x.db",
                 "HOSTS_PERMITIDOS": "a.com, b.com,,", "CORS_ORIGENS": "https://x.github.io", "JWT_MINUTOS": "5",
                 "VISITANTE_HORAS": "2", "LIMITE_VISITANTES": "3", "PEDIDOS_POR_MINUTO": "4", "ENTRADAS_POR_MINUTO": "",
                 "VISITANTES_POR_HORA": "6", "LIMPEZA_MINUTOS": "7", "CONFIAR_PROXY": "sim"}.items():
        ambiente.setenv(k, v)
    c = cfg.Config.do_ambiente()
    assert c.demo and c.url_banco == "sqlite:////tmp/x.db" and c.hosts_permitidos == ("a.com", "b.com")
    assert (c.jwt_minutos, c.visitante_horas, c.limite_visitantes, c.pedidos_por_minuto) == (5, 2, 3, 4)
    assert c.entradas_por_minuto == 10  # vazio = padrão
    assert (c.visitantes_por_hora, c.limpeza_minutos, c.confiar_proxy, c.cors_origens) == (6, 7, True, ("https://x.github.io",))


@pytest.mark.parametrize("variaveis, trecho", [
    ({"MODO": "producao"}, "MODO precisa ser"),
    ({"MODO": "demo"}, "JWT_SEGREDO"),
    ({"MODO": "demo", "JWT_SEGREDO": "curto"}, "JWT_SEGREDO"),
    ({"MODO": "demo", "JWT_SEGREDO": "troque-isto-por-um-segredo-aleatorio-bem-longo"}, "JWT_SEGREDO"),
    ({"MODO": "demo", "JWT_SEGREDO": SEGREDO_BOM, "JWT_MINUTOS": "0"}, "pelo menos 1"),
    ({"MODO": "demo", "JWT_SEGREDO": SEGREDO_BOM, "VISITANTE_HORAS": "0"}, "pelo menos 1"),
    ({"LIMITE_VISITANTES": "dez"}, "LIMITE_VISITANTES precisa ser um número inteiro"),
])
def test_config_invalida_nao_sobe(ambiente, variaveis, trecho):
    for k, v in variaveis.items():
        ambiente.setenv(k, v)
    with pytest.raises(cfg.ErroConfig, match=trecho):
        cfg.Config.do_ambiente()


# ------------------------------------------------------------------ api/__main__.py
def _porta():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _ambiente_limpo(**extra):
    env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "MODO", "JWT_SEGREDO")}
    return {**env, "PYTHONUNBUFFERED": "1", **extra}


def test_linha_de_comando_recusa_configuracao_invalida(tmp_path):
    r = subprocess.run([sys.executable, "-m", "api", str(_porta()), "--banco", str(tmp_path / "v2.db")], cwd=RAIZ,
                       env=_ambiente_limpo(MODO="demo", JWT_SEGREDO="curto"), capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "Configuração inválida" in r.stderr
    assert not (tmp_path / "v2.db").exists()  # nem chegou a criar o banco


@pytest.mark.parametrize("modo", ["local", "demo"])
def test_linha_de_comando_sobe_e_responde(tmp_path, modo):
    porta = _porta()
    proc = subprocess.Popen([sys.executable, "-m", "api", str(porta), "--banco", str(tmp_path / "v2.db")], cwd=RAIZ,
                            env=_ambiente_limpo(MODO=modo, JWT_SEGREDO=SEGREDO_BOM), stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/estado", timeout=2) as r:
                    status = r.status
                break
            except urllib.error.HTTPError as e:
                status = e.code
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("a API não subiu")
        assert status == (401 if modo == "demo" else 200)  # no modo demo, sem login não há dados
    finally:
        proc.terminate()
        saida = proc.communicate(timeout=10)[0]
    assert f"MODO={modo}" in saida and (tmp_path / "v2.db").exists()


# ------------------------------------------------------------------ api/seguranca.py
def test_cabecalhos_de_seguranca_em_toda_resposta(cliente_v2):
    for r in (cliente_v2.get("/"), cliente_v2.get("/api/estado"), cliente_v2.get("/api/nao-existe")):
        assert r.headers["x-content-type-options"] == "nosniff"
        assert r.headers["x-frame-options"] == "DENY" and r.headers["referrer-policy"] == "no-referrer"


def test_content_length_invalido(cliente_v2):
    r = cliente_v2.post("/api/contas", content=b"{}", headers={"Content-Type": "application/json", "Content-Length": "abc"})
    assert r.status_code == 400 and r.json()["erro"] == "Content-Length inválido."


def test_corpo_em_pedacos_dentro_do_limite_e_aceito(cliente_v2):
    def pedacos():
        yield b'{"nome": "Conta em '
        yield b'peda\xc3\xa7os", "saldo": "10,50"}'
    r = cliente_v2.post("/api/contas", content=pedacos(), headers={"Content-Type": "application/json"})
    assert r.status_code == 200, r.text
    conta = next(c for c in cliente_v2.get("/api/estado").json()["contas"] if c["id"] == r.json()["id"])
    assert conta["nome"] == "Conta em pedaços" and conta["saldo"] == 10.5


def test_corpo_em_pedacos_que_nao_e_json(cliente_v2):
    r = cliente_v2.post("/api/contas", content=iter([b"nome=x"]), headers={"Content-Type": "text/plain"})
    assert r.status_code == 415


@pytest.mark.parametrize("host, origem, ok", [
    ("localhost", "http://localhost", True), ("localhost:8080", "http://localhost:8080", True),
    ("localhost:8080", "http://127.0.0.1:8080", True), ("localhost:8080", "https://localhost:8080", True),
    ("localhost:8080", "http://localhost:9999", False), ("localhost:8080", "http://localhost", False),
    ("localhost", "https://evil.example", False), ("localhost", "null", False),
])
def test_origem_precisa_ser_o_proprio_site_com_a_mesma_porta(cliente_v2, host, origem, ok):
    r = cliente_v2.post("/api/contas", json={"nome": "x", "saldo": 1}, headers={"Origin": origem, "Host": host})
    assert (r.status_code == 200) is ok, (origem, r.status_code, r.text)
