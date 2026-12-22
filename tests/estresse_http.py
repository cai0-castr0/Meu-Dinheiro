"""Teste de estresse por HTTP de verdade: muitos clientes ao mesmo tempo contra um servidor no ar.

    python tests/estresse_http.py                 # v1, API v2 no SQLite e (com MD_TESTE_POSTGRES) no PostgreSQL
    python tests/estresse_http.py --clientes 64 --pedidos 150

Cada cliente mistura leituras do estado inteiro, lançamentos de receita e despesa, edições e
exclusões, numa conta compartilhada por todos. No fim confere a regra que não pode falhar:
saldo final = saldo inicial + receitas - despesas das transações que sobraram (no centavo),
nenhuma resposta 5xx e nenhuma conexão recusada. Mostra vazão e latência (p50, p95, p99).
Nunca toca em dados/: cada servidor sobe num banco temporário.
"""

import argparse
import json
import os
import random
import socket
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _porta():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def pedir(base, metodo, caminho, corpo=None):
    dados = None if corpo is None else json.dumps(corpo).encode()
    req = urllib.request.Request(base + caminho, data=dados, method=metodo,
                                 headers={"Content-Type": "application/json"} if dados else {})
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read() or b"null"), time.perf_counter() - t0
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null"), time.perf_counter() - t0


def subir(nome, url_pg=None):
    porta = _porta()
    if nome == "v1":
        args = [sys.executable, str(RAIZ / "tests" / "servidor_teste.py"), str(porta)]
    else:
        args = [sys.executable, str(RAIZ / "tests" / "servidor_teste_v2.py"), str(porta)] + ([f"--url={url_pg}"] if url_pg else [])
    proc = subprocess.Popen(args, cwd=RAIZ, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert "pronto" in proc.stdout.readline(), f"{nome} não subiu"
    return proc, f"http://127.0.0.1:{porta}/api"


def centavos(v):
    return int((Decimal(str(v)) * 100).to_integral_value())


def rodar(nome, base, clientes, pedidos):
    _, conta, _ = pedir(base, "POST", "/contas", {"nome": "Estresse", "saldo": 10000})
    id_conta = conta["id"]
    inicial = centavos(next(c["saldo"] for c in pedir(base, "GET", "/estado")[1]["contas"] if c["id"] == id_conta))
    latencias, erros, status_5xx, recusas = [], [], [], 0
    trava = threading.Lock()

    def cliente(semente):
        nonlocal recusas
        rng = random.Random(semente)
        meus = []
        for _ in range(pedidos):
            sorteio = rng.random()
            try:
                if sorteio < 0.25:
                    r = pedir(base, "GET", "/estado")
                elif sorteio < 0.75 or not meus:
                    tipo = rng.choice(["income", "expense"])
                    r = pedir(base, "POST", "/transacoes", {
                        "titulo": f"c{semente}", "data": "2026-12-01", "tipo": tipo, "origemTipo": "conta", "origemId": id_conta,
                        "categoria": "salario" if tipo == "income" else "alimentacao",
                        "valor": f"{rng.randint(1, 50000) / 100:.2f}".replace(".", ",")})
                    if r[0] == 200:
                        meus.append(r[1]["id"])
                elif sorteio < 0.88:
                    id_ = rng.choice(meus)
                    r = pedir(base, "PUT", f"/transacoes/{id_}", {
                        "titulo": "editada", "data": "2026-12-02", "tipo": "expense", "origemTipo": "conta", "origemId": id_conta,
                        "categoria": "moradia", "valor": f"{rng.randint(1, 50000) / 100:.2f}"})
                else:
                    id_ = meus.pop(rng.randrange(len(meus)))
                    r = pedir(base, "DELETE", f"/transacoes/{id_}")
                with trava:
                    latencias.append(r[2])
                    if r[0] >= 500:
                        status_5xx.append((r[0], r[1]))
                    elif r[0] != 200 and r[0] != 400:  # 400 = saldo/limite recusado, permitido
                        erros.append((r[0], r[1]))
            except OSError as e:
                with trava:
                    recusas += 1
                    erros.append(("conexão", str(e)))

    t0 = time.perf_counter()
    fios = [threading.Thread(target=cliente, args=(i,)) for i in range(clientes)]
    for f in fios:
        f.start()
    for f in fios:
        f.join()
    duracao = time.perf_counter() - t0

    estado = pedir(base, "GET", "/estado")[1]
    saldo = centavos(next(c["saldo"] for c in estado["contas"] if c["id"] == id_conta))
    nossas = [t for t in estado["transacoes"] if t.get("origemTipo") == "conta" and t.get("origemId") == id_conta]
    esperado = inicial + sum(centavos(t["valor"]) * (1 if t["tipo"] == "income" else -1) for t in nossas)
    q = statistics.quantiles(latencias, n=100)
    resultado = {
        "servidor": nome, "clientes": clientes, "pedidos": len(latencias), "segundos": round(duracao, 1),
        "pedidos_por_segundo": round(len(latencias) / duracao), "p50_ms": round(q[49] * 1000), "p95_ms": round(q[94] * 1000),
        "p99_ms": round(q[98] * 1000), "respostas_5xx": len(status_5xx), "outros_erros": len(erros), "conexoes_recusadas": recusas,
        "transacoes_restantes": len(nossas), "saldo_confere": saldo == esperado,
    }
    print(json.dumps(resultado, ensure_ascii=False), flush=True)
    return resultado, status_5xx[:3] + erros[:3]


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--clientes", type=int, default=40)
    p.add_argument("--pedidos", type=int, default=100, help="pedidos por cliente")
    args = p.parse_args()
    alvos = [("v1", None), ("v2-sqlite", None)]
    admin = None
    if os.environ.get("MD_TESTE_POSTGRES"):
        from sqlalchemy import create_engine, text

        admin = create_engine(os.environ["MD_TESTE_POSTGRES"], isolation_level="AUTOCOMMIT")
        with admin.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS md_estresse WITH (FORCE)"))
            c.execute(text("CREATE DATABASE md_estresse"))
        alvos.append(("v2-postgres", os.environ["MD_TESTE_POSTGRES"].rsplit("/", 1)[0] + "/md_estresse"))
    falhou = False
    for nome, url in alvos:
        proc, base = subir("v1" if nome == "v1" else "v2", url)
        try:
            resultado, exemplos = rodar(nome, base, args.clientes, args.pedidos)
        finally:
            proc.terminate()
            proc.wait(timeout=20)
        if resultado["respostas_5xx"] or resultado["outros_erros"] or not resultado["saldo_confere"]:
            falhou = True
            print("  exemplos:", exemplos)
    if admin is not None:
        with admin.connect() as c:
            c.execute(text("DROP DATABASE IF EXISTS md_estresse WITH (FORCE)"))
    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
