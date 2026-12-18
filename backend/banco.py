"""Conexão com o SQLite e criação do banco.

O arquivo do banco fica em dados/meu-dinheiro.db (fora do Git). Na primeira
execução o esquema (esquema.sql) é criado e os dados de exemplo
(dados_iniciais.sql) são gravados.
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

PASTA_BACKEND = Path(__file__).resolve().parent
RAIZ = PASTA_BACKEND.parent
PASTA_DADOS = RAIZ / "dados"
ARQUIVO_BANCO = PASTA_DADOS / "meu-dinheiro.db"

VERSAO_ESQUEMA = "1"


def conectar():
    """Abre uma conexão nova, com chaves estrangeiras ligadas e linhas como dicionário."""
    con = sqlite3.connect(ARQUIVO_BANCO)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


@contextmanager
def transacao():
    """Bloco atômico: tudo dentro dele é gravado junto, ou nada é gravado se der erro."""
    con = conectar()
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def inicializar():
    """Cria a pasta, as tabelas e, se o banco for novo, os dados de exemplo."""
    PASTA_DADOS.mkdir(exist_ok=True)
    novo = not ARQUIVO_BANCO.exists()
    with transacao() as con:
        con.executescript((PASTA_BACKEND / "esquema.sql").read_text(encoding="utf-8"))
        if novo:
            con.executescript((PASTA_BACKEND / "dados_iniciais.sql").read_text(encoding="utf-8"))
        con.execute(
            "INSERT OR REPLACE INTO configuracao (chave, valor) VALUES ('versao_esquema', ?)",
            (VERSAO_ESQUEMA,),
        )
    return novo


def ler_config(con, chave):
    linha = con.execute("SELECT valor FROM configuracao WHERE chave = ?", (chave,)).fetchone()
    return linha["valor"] if linha else None


def gravar_config(con, chave, valor):
    con.execute("INSERT OR REPLACE INTO configuracao (chave, valor) VALUES (?, ?)", (chave, str(valor)))
