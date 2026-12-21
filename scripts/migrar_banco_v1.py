"""Passa um banco da v1 (servidor.py) para o formato da API v2 (py -m api).

    py scripts/migrar_banco_v1.py --origem C:\\copia\\meu-dinheiro.db --destino C:\\copia\\meu-dinheiro-v2.db

Antes de rodar no seu banco pessoal:
1. pare o servidor e faça um backup de dados/meu-dinheiro.db;
2. rode o script numa CÓPIA (--origem é aberto só para leitura, mas use uma cópia mesmo assim);
3. abra o resultado com  py -m api --banco C:\\copia\\meu-dinheiro-v2.db  e confira.

O destino não pode existir (o script nunca sobrescreve) e não pode ser o mesmo arquivo
da origem. --destino também aceita uma URL do PostgreSQL vazio (postgresql+psycopg://...).
Para desfazer, basta apagar o arquivo de destino: a origem não muda.
"""
import argparse
import sqlite3
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from sqlalchemy import func, select  # noqa: E402

from api.config import Config  # noqa: E402
from api.db import Banco  # noqa: E402
from api.migracao_v1 import copiar_banco_v1  # noqa: E402
from api.migracoes import atualizar  # noqa: E402
from api.modelos import Categoria, Conta  # noqa: E402
from api import servicos  # noqa: E402


class ErroMigracao(Exception):
    pass


def _url(destino):
    return destino if "://" in str(destino) else f"sqlite:///{Path(destino).resolve()}"


def migrar(origem, destino):
    origem = Path(origem).resolve()
    if not origem.exists():
        raise ErroMigracao(f"{origem} não existe.")
    url = _url(destino)
    if url.startswith("sqlite"):
        alvo = Path(url.split("///", 1)[1])
        if alvo == origem:
            raise ErroMigracao("O destino não pode ser o mesmo arquivo da origem.")
        if alvo.exists():
            raise ErroMigracao(f"{alvo} já existe. O script nunca sobrescreve: escolha outro destino.")
    # modo somente leitura: nada na origem muda
    con = sqlite3.connect(f"file:{origem.as_posix()}?mode=ro", uri=True)
    try:
        versao = con.execute("SELECT valor FROM configuracao WHERE chave = 'versao_esquema'").fetchone()
    except sqlite3.DatabaseError as e:
        con.close()
        raise ErroMigracao(f"{origem} não parece um banco do Meu Dinheiro v1 ({e}).")
    criado = Path(url.split("///", 1)[1]) if url.startswith("sqlite") else None
    try:
        _copiar(con, url, origem, versao)
    except BaseException:
        if criado is not None:  # não deixa um banco pela metade para trás
            for sufixo in ("", "-wal", "-shm"):
                Path(str(criado) + sufixo).unlink(missing_ok=True)
        raise
    finally:
        con.close()
    return _copiar.relatorio


def _copiar(con, url, origem, versao):
    atualizar(url)
    banco = Banco(url)
    try:
        with banco.transacao() as s:
            if s.scalar(select(func.count()).select_from(Conta)) or s.scalar(select(func.count()).select_from(Categoria)):
                raise ErroMigracao("O banco de destino já tem dados.")
            relatorio = copiar_banco_v1(con, s)
            servicos.gravar_config(s, "inicializado", servicos.hoje().isoformat())
            servicos.gravar_config(s, "migrado_da_v1", f"{origem.name} (esquema {versao[0] if versao else '?'})")
    finally:
        banco.fechar()
    _copiar.relatorio = relatorio


def main(argv=None):
    p = argparse.ArgumentParser(description="Converte um banco da v1 para a API v2.")
    p.add_argument("--origem", required=True, help="banco da v1 (use uma cópia)")
    p.add_argument("--destino", required=True, help="arquivo .db novo (ou URL de um PostgreSQL vazio)")
    args = p.parse_args(argv)
    try:
        r = migrar(args.origem, args.destino)
    except ErroMigracao as e:
        print("Não migrado:", e, file=sys.stderr)
        return 2
    print(f"Migrado: {r['contas']} contas, {r['cartoes']} cartões, {r['transacoes']} transações, "
          f"{r['metas']} metas, {r['aportes']} aportes.")
    for ajuste in r["ajustes"]:
        print("  ajuste:", ajuste)
    return 0


if __name__ == "__main__":
    sys.exit(main())
