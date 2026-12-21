"""Ponte usada por tests/paridade-demo.mjs: recebe pedidos, um por linha (JSON
{"metodo", "caminho", "corpo"}), executa na API v2 de verdade (FastAPI, num banco
SQLite temporário) e responde uma linha JSON {"status", "corpo"}.

A primeira resposta, antes de qualquer pedido, é {"esquema", "tabelas"} do banco
recém-criado pelo Alembic, para a demo (js/data/demo.js) começar do mesmo ponto e o
teste conferir que o esquema da demo é o mesmo da API. Com --seed, começa dos dados do seed (os mesmos da demo). A rota /api/sincronizar recebe
pronto, no corpo, o que a Pluggy "devolveria"."""
import json
import logging
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))

from fastapi.testclient import TestClient  # noqa: E402

from api.config import Config  # noqa: E402
from api.main import criar_app, inicializar_banco  # noqa: E402
from gerar_demo import ler_banco  # noqa: E402

logging.getLogger("meu_dinheiro").setLevel(logging.ERROR)  # "Dados recusados" é esperado aqui

pasta = Path(tempfile.mkdtemp(prefix="meu-dinheiro-paridade-"))
arquivo = pasta / "v2.db"
config = Config(url_banco=f"sqlite:///{arquivo}")
if "--seed" in sys.argv:  # começa dos mesmos dados da demo do Pages (2 anos de movimento)
    import gerar_demo
    import seed
    seed.gerar_v2(arquivo, semente=gerar_demo.SEMENTE, anos=gerar_demo.ANOS, hoje=gerar_demo.HOJE)
inicializar_banco(config)
app = criar_app(config)
app.state.buscar_nos_bancos = lambda corpo, u=None: corpo
app.state.pluggy.configurada = lambda: True  # a demo sempre está "configurada"


def tabelas():
    esquema, linhas, seq = ler_banco(arquivo)
    return {"esquema": esquema, "tabelas": {**linhas, "seq": seq}}


def responder(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


try:
    with TestClient(app, base_url="http://localhost", raise_server_exceptions=False) as cliente:
        responder(tabelas())
        for linha in sys.stdin:
            if not linha.strip():
                continue
            pedido = json.loads(linha)
            if pedido.get("tabelas"):
                responder(tabelas())
                continue
            r = cliente.request(pedido["metodo"], "/api" + pedido["caminho"],
                                json=pedido.get("corpo") if "corpo" in pedido else None)
            try:
                corpo = r.json()
            except ValueError:
                corpo = r.text
            responder({"status": r.status_code, "corpo": corpo})
finally:
    app.state.banco.fechar()
    shutil.rmtree(pasta, ignore_errors=True)
