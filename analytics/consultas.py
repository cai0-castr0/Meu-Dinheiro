"""Consultas SQL analíticas de analytics/sql/ sobre o esquema `dw`.

Os arquivos .sql são escritos em SQL portável: rodam iguais no DuckDB (painel, Parquet)
e no PostgreSQL (warehouse do docker compose). `abrir()` aceita qualquer saída do ETL.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .etl import ESQUEMA, ORDEM

PASTA_SQL = Path(__file__).resolve().parent / "sql"


def listar() -> list[str]:
    """Nomes das consultas (sem o .sql), na ordem dos arquivos."""
    return [p.stem for p in sorted(PASTA_SQL.glob("*.sql"))]


def sql(nome: str) -> str:
    return (PASTA_SQL / f"{nome}.sql").read_text(encoding="utf-8")


def descricao(nome: str) -> str:
    """O comentário do topo do arquivo, sem os '--'."""
    linhas = []
    for linha in sql(nome).splitlines():
        if not linha.startswith("--"):
            break
        linhas.append(linha.removeprefix("--").strip())
    return " ".join(linhas)


def ler_tabelas(fonte: str) -> dict[str, pd.DataFrame]:
    """Lê as tabelas do dw de: parquet:PASTA, https://.../pasta (Parquet publicado), duckdb:ARQUIVO ou URL do PostgreSQL."""
    if fonte.startswith("parquet:") or fonte.startswith(("http://", "https://")):
        base = fonte.removeprefix("parquet:").rstrip("/")
        return {nome: pd.read_parquet(f"{base}/{nome}.parquet") for nome in ORDEM}
    if fonte.startswith("duckdb:"):
        import duckdb

        con = duckdb.connect(fonte.removeprefix("duckdb:"), read_only=True)
        try:
            q = f'"{con.execute("SELECT current_database()").fetchone()[0]}".{ESQUEMA}'
            return {nome: con.execute(f"SELECT * FROM {q}.{nome}").df() for nome in ORDEM}
        finally:
            con.close()
    from sqlalchemy import create_engine

    engine = create_engine(fonte)
    try:
        with engine.connect() as con:
            return {nome: pd.read_sql_table(nome, con, schema=ESQUEMA) for nome in ORDEM}
    finally:
        engine.dispose()


class Consultas:
    """Executa as consultas num DuckDB em memória montado com as tabelas do dw."""

    def __init__(self, tabelas: dict[str, pd.DataFrame]):
        import duckdb

        self.tabelas = tabelas
        self.con = duckdb.connect(":memory:")
        self.con.execute(f"CREATE SCHEMA {ESQUEMA}")
        for nome, df in tabelas.items():
            self.con.register("carga", df)
            self.con.execute(f"CREATE TABLE {ESQUEMA}.{nome} AS SELECT * FROM carga")
            self.con.unregister("carga")

    def rodar(self, nome: str) -> pd.DataFrame:
        return self.con.execute(sql(nome)).df()

    def fechar(self):
        self.con.close()


def rodar_no_postgres(url: str, nome: str) -> pd.DataFrame:
    """A mesma consulta direto no warehouse PostgreSQL."""
    from sqlalchemy import create_engine, text

    engine = create_engine(url)
    try:
        with engine.connect() as con:
            return pd.read_sql(text(sql(nome)), con)
    finally:
        engine.dispose()
