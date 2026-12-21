"""Conexão com o banco (SQLite ou PostgreSQL) e transações atômicas.

SQLite (uso pessoal): WAL, chaves estrangeiras ligadas, espera de 30 s e
BEGIN IMMEDIATE nas gravações, como a v1. Assim duas gravações nunca leem o
mesmo saldo ao mesmo tempo (itens 1, 2 e 8 do relatório).

PostgreSQL: as regras usam UPDATE ... RETURNING e SELECT ... FOR UPDATE nas
linhas que mudam, o que dá a mesma garantia sem travar o banco inteiro.
"""
from contextlib import contextmanager

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from .modelos import USUARIO_LOCAL

ESPERA_TRAVA = 30  # segundos


def criar_engine(url):
    if url.startswith("sqlite"):
        engine = create_engine(url, connect_args={"timeout": ESPERA_TRAVA, "check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _ao_conectar(dbapi_con, _):
            dbapi_con.isolation_level = None  # as transações são abertas à mão (abaixo)
            cur = dbapi_con.cursor()
            cur.execute("PRAGMA foreign_keys = ON")
            cur.execute(f"PRAGMA busy_timeout = {ESPERA_TRAVA * 1000}")
            if ":memory:" not in url:
                cur.execute("PRAGMA journal_mode = WAL")
            cur.close()

        @event.listens_for(engine, "begin")
        def _ao_comecar(conexao):
            escrita = conexao.get_execution_options().get("escrita", True)
            conexao.exec_driver_sql("BEGIN IMMEDIATE" if escrita else "BEGIN")

        return engine
    return create_engine(url, pool_pre_ping=True)


@event.listens_for(Session, "before_flush")
def _dono_das_linhas_novas(sessao, _contexto, _instancias):
    """Linha nova sem usuario_id fica com o dono da sessão (nunca com outro usuário)."""
    dono = sessao.info.get("usuario_id")
    for obj in sessao.new:
        if hasattr(obj, "usuario_id") and getattr(obj, "usuario_id", None) is None and dono is not None:
            obj.usuario_id = dono


class Banco:
    def __init__(self, url):
        self.url = url
        self.engine = criar_engine(url)
        self._escrita = sessionmaker(bind=self.engine.execution_options(escrita=True), expire_on_commit=False)
        self._leitura = sessionmaker(bind=self.engine.execution_options(escrita=False), expire_on_commit=False)

    @property
    def sqlite(self):
        return self.url.startswith("sqlite")

    @contextmanager
    def transacao(self, escrita=True, usuario_id=USUARIO_LOCAL) -> Session:
        """Tudo dentro do bloco é gravado junto, ou nada se der erro.

        usuario_id: dono dos dados que a sessão lê e grava (servicos.uid). O padrão é o
        usuário local (MODO=local); no MODO=demo main.py passa o do token. None = sessão
        sem dono (só para tarefas que mexem em usuários, como a limpeza de visitantes)."""
        sessao = (self._escrita if escrita else self._leitura)()
        if usuario_id is not None:
            sessao.info["usuario_id"] = usuario_id
        try:
            with sessao.begin():
                yield sessao
        finally:
            sessao.close()

    def fechar(self):
        self.engine.dispose()
