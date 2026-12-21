"""Orquestração do ETL com Prefect: tarefas com retry, logs e execução diária.

    python -m analytics.fluxo --destino parquet:/tmp/dw            # roda uma vez agora
    python -m analytics.fluxo --destino URL_DO_POSTGRES --servir   # fica no ar e roda todo dia às 6h (Brasília)

Com o servidor do Prefect no ar (docker compose de analytics/), as execuções, os retries e
os logs aparecem na interface em http://localhost:4200. Sem servidor, o Prefect roda local.
A origem é sempre um banco FICTÍCIO: gerado na hora pelo seed, ou um arquivo indicado em --origem.
"""

from __future__ import annotations

import argparse
import tempfile
from datetime import date

from prefect import flow, get_run_logger, task
from prefect.schedules import Cron

from . import etl

HORARIO = Cron("0 6 * * *", timezone="America/Sao_Paulo")


def vale_tentar_de_novo(task, task_run, state) -> bool:
    """Retry só para falha passageira (banco fora do ar, rede). Erro de regra (ErroEtl), como destino em dados/, não."""
    try:
        state.result()
    except etl.ErroEtl:
        return False
    except Exception:
        return True
    return True


@task(retries=2, retry_delay_seconds=5, retry_condition_fn=vale_tentar_de_novo)
def gerar_origem(pasta: str, semente: int, hoje: date | None) -> str:
    url = etl.banco_ficticio(pasta, semente=semente, hoje=hoje)
    get_run_logger().info("Banco fictício gerado pelo seed (semente %s)", semente)
    return url


@task(retries=3, retry_delay_seconds=10, retry_condition_fn=vale_tentar_de_novo)
def extrair(origem: str) -> dict:
    brutos = etl.extrair(origem)
    get_run_logger().info("Extraído: %s", {k: len(v) for k, v in brutos.items()})
    return brutos


@task
def transformar(brutos: dict, hoje: date | None) -> dict:
    tabelas = etl.transformar(brutos, hoje)
    etl.validar(tabelas)  # se o esquema estrela não fechar, o fluxo para aqui e nada é carregado
    get_run_logger().info("Esquema estrela validado: %s", {k: len(v) for k, v in tabelas.items()})
    return tabelas


@task(retries=3, retry_delay_seconds=15, retry_condition_fn=vale_tentar_de_novo)  # o warehouse pode estar subindo: tenta de novo
def carregar(tabelas: dict, destino: str) -> str:
    onde = etl.carregar(tabelas, destino)
    get_run_logger().info("Carregado em %s", onde)
    return onde


@flow(name="etl-meu-dinheiro", log_prints=True)
def etl_meu_dinheiro(destino: str, origem: str | None = None, semente: int = 42, hoje: date | None = None) -> dict[str, int]:
    """Extrai do banco da API v2 (fictício), transforma no esquema estrela e carrega no destino."""
    with tempfile.TemporaryDirectory() as pasta:
        url = origem or gerar_origem(pasta, semente, hoje)
        tabelas = transformar(extrair(url), hoje)
        carregar(tabelas, destino)
    linhas = {nome: len(tabelas[nome]) for nome in etl.ORDEM}
    print(f"ETL concluído: {linhas['fato_transacao']} transações em {destino.split('@')[-1]}")
    return linhas


def main(argv=None):
    p = argparse.ArgumentParser(description="ETL do Meu Dinheiro Analytics orquestrado pelo Prefect.")
    p.add_argument("--destino", required=True, help="parquet:PASTA, duckdb:ARQUIVO ou URL do PostgreSQL")
    p.add_argument("--origem", help="URL de um banco v2 fictício (padrão: gera um com o seed)")
    p.add_argument("--semente", type=int, default=42)
    p.add_argument("--servir", action="store_true", help="roda agora e depois todo dia às 6h (horário de Brasília)")
    args = p.parse_args(argv)
    parametros = {"destino": args.destino, "origem": args.origem, "semente": args.semente}
    etl_meu_dinheiro(**parametros)
    if args.servir:
        etl_meu_dinheiro.serve(name="diario", schedules=[HORARIO], parameters=parametros,
                               description="ETL diário com dados fictícios")


if __name__ == "__main__":
    main()
