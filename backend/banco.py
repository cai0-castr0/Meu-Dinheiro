"""Conexão com o SQLite e criação do banco.

O arquivo do banco fica em dados/meu-dinheiro.db (fora do Git). Na primeira
execução o esquema (esquema.sql) é criado e os dados de exemplo
(dados_iniciais.sql) são gravados.

Concorrência: o servidor atende vários pedidos ao mesmo tempo (uma thread por
pedido). Para que dois pedidos nunca leiam o mesmo saldo e gravem por cima um
do outro, toda gravação abre a transação com BEGIN IMMEDIATE: ela já começa
segurando o direito de escrita, e o pedido seguinte espera a vez (até
ESPERA_TRAVA segundos) em vez de falhar com "database is locked".
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

PASTA_BACKEND = Path(__file__).resolve().parent
RAIZ = PASTA_BACKEND.parent
PASTA_DADOS = RAIZ / "dados"
ARQUIVO_BANCO = PASTA_DADOS / "meu-dinheiro.db"

VERSAO_ESQUEMA = "3"  # 3: tabela pagamentos_fatura (criada pelo esquema.sql, sem mexer nas outras)
ESPERA_TRAVA = 30  # segundos que um pedido espera outro terminar de gravar


def conectar():
    """Abre uma conexão nova, com chaves estrangeiras ligadas e linhas como dicionário.

    isolation_level=None: as transações são abertas à mão (BEGIN ...) em transacao().
    """
    con = sqlite3.connect(ARQUIVO_BANCO, timeout=ESPERA_TRAVA, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute(f"PRAGMA busy_timeout = {ESPERA_TRAVA * 1000}")
    return con


@contextmanager
def transacao(escrita=True):
    """Bloco atômico: tudo dentro dele é gravado junto, ou nada é gravado se der erro.

    escrita=True usa BEGIN IMMEDIATE (fila única de gravação); escrita=False é
    só leitura e, no modo WAL, não espera nem atrasa as gravações.
    """
    con = conectar()
    try:
        con.execute("BEGIN IMMEDIATE" if escrita else "BEGIN")
        yield con
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:
            con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def inicializar():
    """Cria a pasta, as tabelas e, se o banco for novo, os dados de exemplo."""
    PASTA_DADOS.mkdir(exist_ok=True)
    novo = not ARQUIVO_BANCO.exists()
    con = conectar()
    try:
        # WAL: leituras não esperam gravações e gravações não esperam leituras.
        con.execute("PRAGMA journal_mode = WAL")
    finally:
        con.close()
    with transacao() as con:
        for comando in _comandos((PASTA_BACKEND / "esquema.sql").read_text(encoding="utf-8")):
            con.execute(comando)
        _migrar(con)
        if novo:
            for comando in _comandos((PASTA_BACKEND / "dados_iniciais.sql").read_text(encoding="utf-8")):
                con.execute(comando)
        gravar_config(con, "versao_esquema", VERSAO_ESQUEMA)
    return novo


# Colunas que entraram depois da versão 1. CREATE TABLE IF NOT EXISTS não mexe
# numa tabela que já existe, então um banco antigo recebe a coluna aqui.
COLUNAS_NOVAS = [
    ("contas", "externo_id", "TEXT"),
    ("cartoes", "externo_id", "TEXT"),
    ("transacoes", "externo_id", "TEXT"),
]


def _migrar(con):
    """Atualiza um banco antigo para o esquema atual sem perder nada."""
    for tabela, coluna, tipo in COLUNAS_NOVAS:
        existentes = {r["name"] for r in con.execute(f"PRAGMA table_info({tabela})")}
        if coluna not in existentes:
            con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
    # UNIQUE: a mesma conta/cartão/transação do banco nunca entra duas vezes
    # (várias linhas com NULL continuam permitidas: são as lançadas à mão).
    for tabela in ("contas", "cartoes", "transacoes"):
        con.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS idx_{tabela}_externo ON {tabela}(externo_id)")


def _comandos(script):
    """Separa um arquivo .sql em comandos (executescript faria COMMIT no meio da transação)."""
    atual = ""
    for linha in script.splitlines(keepends=True):
        if linha.lstrip().startswith("--"):
            continue
        atual += linha
        if sqlite3.complete_statement(atual):
            if atual.strip():
                yield atual
            atual = ""
    if atual.strip():
        yield atual


def ler_config(con, chave):
    linha = con.execute("SELECT valor FROM configuracao WHERE chave = ?", (chave,)).fetchone()
    return linha["valor"] if linha else None


def gravar_config(con, chave, valor):
    con.execute("INSERT OR REPLACE INTO configuracao (chave, valor) VALUES (?, ?)", (chave, str(valor)))
