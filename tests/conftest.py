"""Configuração comum dos testes (pytest).

Regra do projeto: nenhum teste abre dados/meu-dinheiro.db. Antes de qualquer
teste o backend já aponta para uma pasta temporária, cada teste ganha um banco
novo e, no fim de cada teste, uma trava confere que o banco usado não estava em dados/.
"""
import itertools
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

PASTA_TESTES = Path(__file__).resolve().parent
RAIZ = PASTA_TESTES.parent
for caminho in (RAIZ, PASTA_TESTES, RAIZ / "scripts"):
    if str(caminho) not in sys.path:
        sys.path.insert(0, str(caminho))

from backend import banco, pluggy, rotas  # noqa: E402

DADOS_REAIS = (RAIZ / "dados").resolve()

# Em cerca de 1% das execuções o Node 22 trava ao ENCERRAR, já com o resultado todo escrito: o fio principal
# espera para sempre uma compilação JIT que roda em outro fio. Medido com 600 a 800 execuções por opção: sem a
# opção, 6 travadas em 600; com ela, 0 em 800. Só afeta o encerramento do processo do Node, não a demo no navegador.
SEM_TRAVA_DO_NODE = "--no-concurrent-recompilation"


def apontar_para(pasta):
    pasta = Path(pasta)
    banco.PASTA_DADOS = pasta
    banco.ARQUIVO_BANCO = pasta / "meu-dinheiro.db"
    pluggy.ARQUIVO_CONFIG = pasta / "pluggy.json"


def _em_dados_reais(caminho):
    alvo = Path(caminho).resolve()
    return alvo == DADOS_REAIS or DADOS_REAIS in alvo.parents


# Trava 1: mesmo que um teste esqueça a fixture, o backend nunca começa apontando para dados/.
apontar_para(tempfile.mkdtemp(prefix="meu-dinheiro-pytest-"))


@pytest.fixture(autouse=True)
def _trava_dados_reais():
    """Trava 2: falha o teste se, antes ou depois dele, o backend estiver apontando para dados/."""
    assert not _em_dados_reais(banco.ARQUIVO_BANCO), "teste apontando para o banco real"
    yield
    assert not _em_dados_reais(banco.ARQUIVO_BANCO), "teste apontou para o banco real"
    assert not _em_dados_reais(pluggy.ARQUIVO_CONFIG), "teste apontou para dados/pluggy.json"


class Api:
    """Interface comum dos testes: a mesma suíte roda contra a API v1 (backend/) e a v2 (api/)."""
    versao = "?"

    def pedir(self, metodo, caminho, corpo=None):
        raise NotImplementedError

    def ok(self, metodo, caminho, corpo=None):
        status, resposta = self.pedir(metodo, caminho, corpo)
        assert status == 200, f"[{self.versao}] {metodo} {caminho} -> {status} {resposta}"
        return resposta

    def estado(self):
        return self.ok("GET", "/estado")

    # atalhos usados em vários testes
    def conta(self, id_):
        return next(c for c in self.estado()["contas"] if c["id"] == id_)

    def cartao(self, id_):
        return next(c for c in self.estado()["cartoes"] if c["id"] == id_)

    def meta(self, id_):
        return next(m for m in self.estado()["metas"] if m["id"] == id_)

    def nova_conta(self, nome="Conta teste", saldo=0):
        return self.ok("POST", "/contas", {"nome": nome, "saldo": saldo})["id"]

    def novo_cartao(self, nome="Cartão teste", limite=1000, usado=0):
        return self.ok("POST", "/cartoes", {"nome": nome, "limiteTotal": limite, "limiteUsado": usado,
                                            "fechamento": 5, "vencimento": 12})["id"]

    def lancar(self, valor, origem_tipo, origem_id, tipo="expense", categoria=None, data="2026-12-01", titulo="Teste"):
        corpo = {"titulo": titulo, "data": data, "categoria": categoria or ("salario" if tipo == "income" else "alimentacao"),
                 "tipo": tipo, "valor": valor, "origemTipo": origem_tipo, "origemId": origem_id}
        return self.pedir("POST", "/transacoes", corpo)

    def nova_meta(self, alvo=1000, atual=0, titulo="Meta teste"):
        return self.ok("POST", "/metas", {"titulo": titulo, "valorAlvo": alvo, "valorAtual": atual,
                                          "prioridade": "Média"})["id"]


class ApiV1(Api):
    """Chama a API v1 exatamente como o servidor HTTP chamaria (rotas.atender), sem rede."""
    versao = "v1"

    def pedir(self, metodo, caminho, corpo=None):
        return rotas.atender(metodo, "/api" + caminho, corpo if corpo is not None else {}, registrar=lambda *a: None)


class ApiV2(Api):
    """Chama a API v2 (FastAPI) pelo TestClient, com Host localhost como o navegador."""
    versao = "v2"

    def __init__(self, cliente):
        self.cliente = cliente

    def pedir(self, metodo, caminho, corpo=None):
        r = self.cliente.request(metodo, "/api" + caminho, json=corpo)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, r.text


TABELAS_DE_DADOS = ("pagamentos_fatura", "aportes_meta", "transacoes", "metas", "compras_planejadas", "compras_rapidas", "contas", "cartoes")


@pytest.fixture
def pasta_banco(tmp_path, monkeypatch):
    """Pasta temporária só deste teste, com o backend v1 apontando para ela."""
    monkeypatch.setattr(banco, "PASTA_DADOS", tmp_path)
    monkeypatch.setattr(banco, "ARQUIVO_BANCO", tmp_path / "meu-dinheiro.db")
    monkeypatch.setattr(pluggy, "ARQUIVO_CONFIG", tmp_path / "pluggy.json")
    return tmp_path


# ------------------------------------------------------------------ API v2
URL_POSTGRES = os.environ.get("MD_TESTE_POSTGRES")  # ex.: postgresql+psycopg://postgres@localhost/postgres
_contador = itertools.count()


@pytest.fixture(scope="session")
def modelo_v2(tmp_path_factory):
    """Banco v2 com os dados de exemplo, criado uma vez (Alembic + dados iniciais) e copiado por teste."""
    from api.config import Config
    from api.main import inicializar_banco
    if URL_POSTGRES:
        from sqlalchemy import create_engine, text
        admin = create_engine(URL_POSTGRES, isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS md_modelo"))
            c.execute(text("CREATE DATABASE md_modelo"))
        inicializar_banco(Config(url_banco=_url_pg("md_modelo")))
        yield {"tipo": "postgres", "admin": admin}
        with admin.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS md_modelo"))
        admin.dispose()
    else:
        arquivo = tmp_path_factory.mktemp("modelo-v2") / "modelo.db"
        assert not _em_dados_reais(arquivo)
        inicializar_banco(Config(url_banco=f"sqlite:///{arquivo}"))
        yield {"tipo": "sqlite", "arquivo": arquivo}


def _url_pg(nome):
    base, _ = URL_POSTGRES.rsplit("/", 1)
    return f"{base}/{nome}"


@pytest.fixture
def url_v2(modelo_v2, tmp_path):
    """URL de um banco v2 só deste teste, já com os dados de exemplo."""
    if modelo_v2["tipo"] == "sqlite":
        destino = tmp_path / "v2.db"
        shutil.copy(modelo_v2["arquivo"], destino)
        yield f"sqlite:///{destino}"
    else:
        from sqlalchemy import text
        nome = f"md_t{os.getpid()}_{next(_contador)}"
        with modelo_v2["admin"].connect() as c:
            c.execute(text(f"CREATE DATABASE {nome} TEMPLATE md_modelo"))
        yield _url_pg(nome)
        with modelo_v2["admin"].connect() as c:
            c.execute(text(f"DROP DATABASE IF EXISTS {nome} WITH (FORCE)"))


@pytest.fixture
def app_v2(url_v2, pasta_banco):
    from api.config import Config
    from api.main import criar_app
    app = criar_app(Config(url_banco=url_v2))
    yield app
    app.state.banco.fechar()


@pytest.fixture
def cliente_v2(app_v2):
    from fastapi.testclient import TestClient
    with TestClient(app_v2, base_url="http://localhost", raise_server_exceptions=False) as cliente:
        yield cliente


# ------------------------------------------------------ fixtures das duas versões
@pytest.fixture(params=["v1", "v2"])
def versao(request):
    return request.param


@pytest.fixture
def api(versao, request):
    """Banco novo com os dados de exemplo do primeiro uso, na versão do parâmetro."""
    if versao == "v1":
        request.getfixturevalue("pasta_banco")
        banco.inicializar()
        return ApiV1()
    return ApiV2(request.getfixturevalue("cliente_v2"))


@pytest.fixture
def api_vazia(api):
    """Banco novo sem contas, cartões, transações nem metas (só as categorias)."""
    if isinstance(api, ApiV1):
        with banco.transacao() as con:
            for tabela in TABELAS_DE_DADOS:
                con.execute(f"DELETE FROM {tabela}")
    else:
        from sqlalchemy import text
        with api.cliente.app.state.banco.transacao() as s:
            for tabela in TABELAS_DE_DADOS:
                s.execute(text(f"DELETE FROM {tabela}"))
    return api


def pytest_configure(config):
    config.addinivalue_line("markers", "pendente_v1(reason): regra nova que só a v2 tem; na v1 o teste é xfail")


def pytest_collection_modifyitems(items):
    for item in items:
        marca = item.get_closest_marker("pendente_v1")
        if marca and getattr(item, "callspec", None) and item.callspec.params.get("versao") == "v1":
            item.add_marker(pytest.mark.xfail(reason="só na v2: " + (marca.args[0] if marca.args else ""), strict=True))
