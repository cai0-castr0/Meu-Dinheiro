"""ETL do Meu Dinheiro Analytics: extrai do banco da API v2, limpa e carrega num esquema estrela.

    python -m analytics.etl --seed --destino parquet:analytics/saida
    python -m analytics.etl --origem sqlite:////tmp/ficticio.db --destino duckdb:/tmp/dw.duckdb
    python -m analytics.etl --seed --destino postgresql+psycopg://usuario:senha@localhost/dw

Tabelas do esquema `dw`:
  fato_transacao  uma linha por transação (valores em centavos, como na API: sem erro de arredondamento)
  dim_tempo       um dia por linha, do primeiro ao último mês com movimento
  dim_categoria   categorias do orçamento (com o limite mensal)
  dim_conta       contas bancárias e cartões de crédito (a origem do dinheiro)
  dim_tipo        receita ou despesa
e duas fotografias do momento da carga, para o painel: foto_cartao e foto_meta.

Regra do projeto: a origem nunca pode ser a pasta dados/ (banco pessoal real).
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
ESQUEMA = "dw"
ORDEM = ["dim_tempo", "dim_tipo", "dim_categoria", "dim_conta", "fato_transacao", "foto_cartao", "foto_meta"]
CHAVES = {  # chave primária e estrangeiras, criadas no PostgreSQL e no DuckDB
    "dim_tempo": ("data_id", {}),
    "dim_tipo": ("tipo_id", {}),
    "dim_categoria": ("categoria_id", {}),
    "dim_conta": ("conta_id", {}),
    "fato_transacao": ("transacao_id", {"data_id": "dim_tempo", "tipo_id": "dim_tipo",
                                        "categoria_id": "dim_categoria", "conta_id": "dim_conta"}),
    "foto_cartao": ("conta_id", {"conta_id": "dim_conta"}),
    "foto_meta": ("meta_id", {"categoria_id": "dim_categoria"}),
}
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
SEM_CATEGORIA = "sem_categoria"


class ErroEtl(Exception):
    pass


def _dentro_de_dados(caminho: str | Path) -> bool:
    try:
        Path(caminho).resolve().relative_to(DADOS.resolve())
        return True
    except ValueError:
        return False


def _checar_url(url: str) -> str:
    u = make_url(url)
    if u.get_backend_name() == "sqlite":
        if not u.database or u.database == ":memory:":
            raise ErroEtl("Informe o arquivo SQLite de origem.")
        if _dentro_de_dados(u.database):
            raise ErroEtl("Recusado: o Analytics nunca lê dados/ (lá fica o banco pessoal). Use um banco do seed.")
        if not Path(u.database).exists():
            raise ErroEtl(f"Banco de origem não encontrado: {u.database}")
    return url


# ------------------------------------------------------------------ extrair
def extrair(origem: str, usuario_id: int = 1) -> dict[str, pd.DataFrame]:
    """Lê as tabelas do banco da API v2 (SQLite ou PostgreSQL) de um usuário."""
    engine = create_engine(_checar_url(origem))
    consultas = {
        "contas": "SELECT id, nome, saldo_centavos FROM contas WHERE usuario_id = :u",
        "cartoes": "SELECT id, nome, limite_total_centavos, limite_usado_centavos, fechamento, vencimento"
                   " FROM cartoes WHERE usuario_id = :u",
        "categorias": "SELECT chave, nome, tipo, limite_mensal_centavos, ordem FROM categorias WHERE usuario_id = :u",
        "transacoes": "SELECT id, titulo, data, categoria, tipo, valor_centavos, conta_id, cartao_id FROM transacoes WHERE usuario_id = :u",
        "metas": "SELECT id, titulo, valor_alvo_centavos, categoria, data_limite, prioridade FROM metas WHERE usuario_id = :u",
        "aportes": "SELECT meta_id, data, valor_centavos FROM aportes_meta WHERE usuario_id = :u",
    }
    try:
        with engine.connect() as con:
            return {nome: pd.read_sql(text(sql), con, params={"u": usuario_id}) for nome, sql in consultas.items()}
    finally:
        engine.dispose()


# ------------------------------------------------------------------ transformar
def _dim_tempo(inicio: date, fim: date) -> pd.DataFrame:
    dias = pd.date_range(pd.Timestamp(inicio).replace(day=1), pd.Timestamp(fim) + pd.offsets.MonthEnd(0), freq="D")
    return pd.DataFrame({
        "data_id": dias.strftime("%Y%m%d").astype(int),
        "data": dias.date,
        "ano": dias.year,
        "trimestre": dias.quarter,
        "mes": dias.month,
        "nome_mes": [MESES[m - 1] for m in dias.month],
        "ano_mes": dias.strftime("%Y-%m"),
        "dia": dias.day,
        "dia_semana": dias.dayofweek + 1,  # 1 = segunda
        "fim_de_semana": dias.dayofweek >= 5,
    })


def transformar(brutos: dict[str, pd.DataFrame], hoje: date | None = None) -> dict[str, pd.DataFrame]:
    """Limpa os dados e monta o esquema estrela (só pandas, sem banco)."""
    tx = brutos["transacoes"].copy()
    # limpeza: datas como data, títulos sem espaços sobrando, tipos válidos, sem duplicadas, valores positivos
    tx["data"] = pd.to_datetime(tx["data"]).dt.date
    tx["titulo"] = tx["titulo"].astype(str).str.strip().str.replace(r"\s+", " ", regex=True)
    tx = tx[tx["tipo"].isin(["income", "expense"]) & (tx["valor_centavos"] > 0)]
    tx = tx.drop_duplicates(subset="id").sort_values(["data", "id"]).reset_index(drop=True)

    cat = brutos["categorias"].sort_values(["ordem", "chave"]).reset_index(drop=True)
    desconhecidas = sorted(set(tx["categoria"]) - set(cat["chave"]))
    if desconhecidas or tx["categoria"].isna().any():  # categoria apagada ou vazia: vai para "sem categoria"
        tx["categoria"] = tx["categoria"].where(tx["categoria"].isin(cat["chave"]), SEM_CATEGORIA)
        cat = pd.concat([cat, pd.DataFrame([{"chave": SEM_CATEGORIA, "nome": "Sem categoria", "tipo": "expense",
                                             "limite_mensal_centavos": 0, "ordem": 999}])], ignore_index=True)
    dim_categoria = pd.DataFrame({
        "categoria_id": range(1, len(cat) + 1),
        "chave": cat["chave"],
        "nome": cat["nome"],
        "tipo": cat["tipo"],
        "limite_mensal_centavos": cat["limite_mensal_centavos"].fillna(0).astype("int64"),
    })

    dim_tipo = pd.DataFrame({"tipo_id": [1, 2], "tipo": ["income", "expense"], "nome": ["Receita", "Despesa"], "sinal": [1, -1]})

    contas, cartoes = brutos["contas"], brutos["cartoes"]
    dim_conta = pd.concat([
        pd.DataFrame({"origem": "conta", "origem_id": contas["id"], "nome": contas["nome"], "limite_total_centavos": pd.NA}),
        pd.DataFrame({"origem": "cartao", "origem_id": cartoes["id"], "nome": cartoes["nome"],
                      "limite_total_centavos": cartoes["limite_total_centavos"]}),
        pd.DataFrame([{"origem": "nenhuma", "origem_id": 0, "nome": "Sem conta", "limite_total_centavos": pd.NA}]),
    ], ignore_index=True)
    dim_conta.insert(0, "conta_id", range(1, len(dim_conta) + 1))
    dim_conta["origem_id"] = dim_conta["origem_id"].astype("int64")
    dim_conta["limite_total_centavos"] = dim_conta["limite_total_centavos"].astype("Int64")
    chave_conta = {(o, int(i)): c for c, o, i in dim_conta[["conta_id", "origem", "origem_id"]].itertuples(index=False)}

    def conta_da(linha):
        if pd.notna(linha.cartao_id):
            return chave_conta.get(("cartao", int(linha.cartao_id)), chave_conta[("nenhuma", 0)])
        if pd.notna(linha.conta_id):
            return chave_conta.get(("conta", int(linha.conta_id)), chave_conta[("nenhuma", 0)])
        return chave_conta[("nenhuma", 0)]

    hoje = hoje or date.today()
    datas = list(tx["data"]) + [hoje]
    dim_tempo = _dim_tempo(min(datas), max(datas))

    sinal = tx["tipo"].map({"income": 1, "expense": -1})
    fato = pd.DataFrame({
        "transacao_id": tx["id"].astype("int64"),
        "data_id": pd.to_datetime(tx["data"]).dt.strftime("%Y%m%d").astype(int),
        "tipo_id": tx["tipo"].map({"income": 1, "expense": 2}),
        "categoria_id": tx["categoria"].map(dict(zip(dim_categoria["chave"], dim_categoria["categoria_id"], strict=True))),
        "conta_id": [conta_da(linha) for linha in tx.itertuples(index=False)] if len(tx) else pd.Series([], dtype="int64"),
        "titulo": tx["titulo"],
        "valor_centavos": tx["valor_centavos"].astype("int64"),  # sempre positivo; o tipo diz se entra ou sai
        "valor_assinado_centavos": (sinal * tx["valor_centavos"]).astype("int64"),  # receita +, despesa -
    })

    foto_cartao = pd.DataFrame({
        "conta_id": [chave_conta[("cartao", int(i))] for i in cartoes["id"]],
        "nome": cartoes["nome"],
        "limite_total_centavos": cartoes["limite_total_centavos"].astype("int64"),
        "limite_usado_centavos": cartoes["limite_usado_centavos"].astype("int64"),
        "uso_pct": (cartoes["limite_usado_centavos"] / cartoes["limite_total_centavos"].where(cartoes["limite_total_centavos"] > 0)
                    * 100).round(1).fillna(0.0),
        "fechamento": cartoes["fechamento"],
        "vencimento": cartoes["vencimento"],
        "data_foto": hoje,
    })

    metas, aportes = brutos["metas"], brutos["aportes"]
    guardado = aportes.groupby("meta_id")["valor_centavos"].sum()
    id_cat = dict(zip(dim_categoria["chave"], dim_categoria["categoria_id"], strict=True))
    foto_meta = pd.DataFrame({
        "meta_id": metas["id"].astype("int64"),
        "titulo": metas["titulo"],
        "categoria_id": metas["categoria"].map(id_cat).astype("Int64"),
        "valor_alvo_centavos": metas["valor_alvo_centavos"].astype("int64"),
        "valor_guardado_centavos": metas["id"].map(guardado).fillna(0).astype("int64"),
        "data_limite": pd.to_datetime(metas["data_limite"]).dt.date,
        "prioridade": metas["prioridade"],
        "data_foto": hoje,
    })
    foto_meta["progresso_pct"] = (foto_meta["valor_guardado_centavos"] / foto_meta["valor_alvo_centavos"] * 100).round(1)

    return {"dim_tempo": dim_tempo, "dim_tipo": dim_tipo, "dim_categoria": dim_categoria, "dim_conta": dim_conta,
            "fato_transacao": fato, "foto_cartao": foto_cartao, "foto_meta": foto_meta}


def validar(tabelas: dict[str, pd.DataFrame]) -> None:
    """Confere a integridade do esquema estrela antes de carregar (o pipeline para se falhar)."""
    for nome, (pk, fks) in CHAVES.items():
        t = tabelas[nome]
        if t[pk].isna().any() or t[pk].duplicated().any():
            raise ErroEtl(f"{nome}.{pk} tem valor vazio ou repetido.")
        for coluna, dim in fks.items():
            valores = t[coluna].dropna()
            soltos = set(valores) - set(tabelas[dim][CHAVES[dim][0]])
            if soltos:
                raise ErroEtl(f"{nome}.{coluna} aponta para {dim} inexistente: {sorted(soltos)[:5]}")


# ------------------------------------------------------------------ carregar
def _ddl_chaves(nome: str) -> list[str]:
    pk, fks = CHAVES[nome]
    sql = [f"ALTER TABLE {ESQUEMA}.{nome} ADD PRIMARY KEY ({pk})"]
    sql += [f"ALTER TABLE {ESQUEMA}.{nome} ADD FOREIGN KEY ({c}) REFERENCES {ESQUEMA}.{d} ({CHAVES[d][0]})" for c, d in fks.items()]
    return sql


def carregar(tabelas: dict[str, pd.DataFrame], destino: str) -> str:
    """Grava as tabelas no destino. Formatos: parquet:PASTA, duckdb:ARQUIVO ou uma URL do PostgreSQL."""
    if destino.startswith("parquet:"):
        pasta = Path(destino.removeprefix("parquet:"))
        if _dentro_de_dados(pasta):
            raise ErroEtl("Recusado: nada do Analytics é gravado em dados/.")
        pasta.mkdir(parents=True, exist_ok=True)
        for nome in ORDEM:
            tabelas[nome].to_parquet(pasta / f"{nome}.parquet", index=False)
        return str(pasta)
    if destino.startswith("duckdb:"):
        import duckdb

        arquivo = destino.removeprefix("duckdb:")
        if arquivo != ":memory:" and _dentro_de_dados(arquivo):
            raise ErroEtl("Recusado: nada do Analytics é gravado em dados/.")
        con = duckdb.connect(arquivo)
        try:  # nome completo (catálogo.esquema.tabela): um arquivo dw.duckdb vira o catálogo "dw", igual ao esquema
            q = f'"{con.execute("SELECT current_database()").fetchone()[0]}".{ESQUEMA}'
            con.execute("BEGIN")
            con.execute(f"DROP SCHEMA IF EXISTS {q} CASCADE")
            con.execute(f"CREATE SCHEMA {q}")
            for nome in ORDEM:  # o DuckDB não aceita ALTER TABLE ADD PRIMARY KEY: as chaves vão no CREATE
                pk, fks = CHAVES[nome]
                con.register("carga", tabelas[nome])
                colunas = con.execute("DESCRIBE SELECT * FROM carga").fetchall()
                defs = [f"{c[0]} {c[1]}" for c in colunas] + [f"PRIMARY KEY ({pk})"]
                defs += [f"FOREIGN KEY ({c}) REFERENCES {q}.{d} ({CHAVES[d][0]})" for c, d in fks.items()]
                con.execute(f"CREATE TABLE {q}.{nome} ({', '.join(defs)})")
                con.execute(f"INSERT INTO {q}.{nome} SELECT * FROM carga")
                con.unregister("carga")
            con.execute("COMMIT")
        finally:
            con.close()
        return arquivo
    # PostgreSQL (ou qualquer banco do SQLAlchemy com schemas)
    engine = create_engine(destino)
    try:
        with engine.begin() as con:  # tudo numa transação: ou o dw inteiro novo, ou o antigo continua
            con.execute(text(f"DROP SCHEMA IF EXISTS {ESQUEMA} CASCADE"))
            con.execute(text(f"CREATE SCHEMA {ESQUEMA}"))
            for nome in ORDEM:
                tabelas[nome].to_sql(nome, con, schema=ESQUEMA, index=False)
                for ddl in _ddl_chaves(nome):
                    con.execute(text(ddl))
    finally:
        engine.dispose()
    return make_url(destino).render_as_string(hide_password=True)


# ------------------------------------------------------------------ origem fictícia
def banco_ficticio(pasta: str | Path, semente: int = 42, anos: int = 3, hoje: date | None = None) -> str:
    """Gera com o seed um banco v2 de dados fictícios e devolve a URL dele."""
    sys.path.insert(0, str(RAIZ / "scripts"))
    import seed

    arquivo = Path(pasta) / "ficticio.db"
    seed.gerar_v2(arquivo, semente=semente, anos=anos, hoje=hoje, forcar=True)
    return f"sqlite:///{arquivo}"


def executar(origem: str, destino: str, hoje: date | None = None, usuario_id: int = 1) -> dict[str, int]:
    """Extrai, transforma, valida e carrega. Devolve quantas linhas cada tabela recebeu."""
    tabelas = transformar(extrair(origem, usuario_id), hoje)
    validar(tabelas)
    carregar(tabelas, destino)
    return {nome: len(tabelas[nome]) for nome in ORDEM}


def main(argv=None):
    p = argparse.ArgumentParser(description="ETL do Meu Dinheiro Analytics (só dados fictícios).")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--origem", help="URL do banco da API v2 (ex.: sqlite:////tmp/ficticio.db)")
    g.add_argument("--seed", action="store_true", help="gera um banco fictício com o seed e usa como origem")
    p.add_argument("--destino", required=True, help="parquet:PASTA, duckdb:ARQUIVO ou URL do PostgreSQL")
    p.add_argument("--hoje", type=date.fromisoformat, default=None, help="AAAA-MM-DD (padrão: hoje)")
    p.add_argument("--semente", type=int, default=42)
    args = p.parse_args(argv)
    try:
        with tempfile.TemporaryDirectory() as pasta:
            origem = banco_ficticio(pasta, args.semente, hoje=args.hoje) if args.seed else args.origem
            linhas = executar(origem, args.destino, args.hoje)
    except ErroEtl as erro:
        sys.exit(str(erro))
    for nome, n in linhas.items():
        print(f"{ESQUEMA}.{nome}: {n} linhas")


if __name__ == "__main__":
    main()
