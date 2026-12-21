"""Configuração comum dos testes (pytest).

Regra do projeto: nenhum teste abre dados/meu-dinheiro.db. Antes de qualquer
teste o backend já aponta para uma pasta temporária, cada teste ganha um banco
novo e, no fim de cada teste, uma trava confere que o banco usado não estava em dados/.
"""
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
    """Chama a API exatamente como o servidor HTTP chamaria (rotas.atender), sem rede."""

    def pedir(self, metodo, caminho, corpo=None):
        return rotas.atender(metodo, "/api" + caminho, corpo if corpo is not None else {}, registrar=lambda *a: None)

    def ok(self, metodo, caminho, corpo=None):
        status, resposta = self.pedir(metodo, caminho, corpo)
        assert status == 200, f"{metodo} {caminho} -> {status} {resposta}"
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


@pytest.fixture
def pasta_banco(tmp_path, monkeypatch):
    """Pasta temporária só deste teste, com o backend apontando para ela."""
    monkeypatch.setattr(banco, "PASTA_DADOS", tmp_path)
    monkeypatch.setattr(banco, "ARQUIVO_BANCO", tmp_path / "meu-dinheiro.db")
    monkeypatch.setattr(pluggy, "ARQUIVO_CONFIG", tmp_path / "pluggy.json")
    return tmp_path


@pytest.fixture
def api(pasta_banco):
    """Banco novo com os dados de exemplo do primeiro uso (backend/dados_iniciais.sql)."""
    banco.inicializar()
    return Api()


@pytest.fixture
def api_vazia(pasta_banco):
    """Banco novo sem contas, cartões, transações nem metas (só as categorias)."""
    banco.inicializar()
    with banco.transacao() as con:
        for tabela in ("aportes_meta", "transacoes", "metas", "compras_planejadas", "compras_rapidas", "contas", "cartoes"):
            con.execute(f"DELETE FROM {tabela}")
    return Api()
