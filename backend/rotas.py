"""Servidor HTTP: entrega o site (index.html, css/, js/) e responde a API em /api/...

Só os arquivos do site são servidos. A pasta dados/ (o banco) e o código
Python ficam inacessíveis pelo navegador, então o usuário não consegue baixar o
banco nem exportar os dados por aqui.
"""
import json
import re
import sqlite3
from http.server import SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import unquote

from . import repositorio as repo
from .banco import RAIZ, transacao

# Caminhos públicos do site. Qualquer outro arquivo responde 404.
ARQUIVOS_PUBLICOS = {"/", "/index.html", "/favicon.ico"}
PASTAS_PUBLICAS = ("css", "js")

N = r"(\d+)"  # um id numérico na URL

# (método, padrão da URL, função). A função recebe (con, corpo, *grupos_da_url).
ROTAS = [
    ("GET", r"/api/estado", lambda con, corpo: repo.estado(con)),

    ("POST", r"/api/contas", lambda con, corpo: {"id": repo.salvar_conta(con, corpo)}),
    ("PUT", rf"/api/contas/{N}", lambda con, corpo, i: {"id": repo.salvar_conta(con, corpo, int(i))}),
    ("DELETE", rf"/api/contas/{N}", lambda con, corpo, i: repo.apagar_conta(con, int(i))),

    ("POST", r"/api/cartoes", lambda con, corpo: {"id": repo.salvar_cartao(con, corpo)}),
    ("PUT", rf"/api/cartoes/{N}", lambda con, corpo, i: {"id": repo.salvar_cartao(con, corpo, int(i))}),
    ("DELETE", rf"/api/cartoes/{N}", lambda con, corpo, i: repo.apagar_cartao(con, int(i))),

    ("PUT", r"/api/categorias/([a-z0-9_]+)", lambda con, corpo, chave: repo.atualizar_limite_categoria(con, chave, corpo)),

    ("POST", r"/api/transacoes", lambda con, corpo: {"id": repo.criar_transacao(con, corpo)}),
    ("PUT", rf"/api/transacoes/{N}", lambda con, corpo, i: {"id": repo.atualizar_transacao(con, int(i), corpo)}),
    ("DELETE", rf"/api/transacoes/{N}", lambda con, corpo, i: repo.apagar_transacao(con, int(i))),

    ("POST", r"/api/metas", lambda con, corpo: {"id": repo.salvar_meta(con, corpo)}),
    ("PUT", rf"/api/metas/{N}", lambda con, corpo, i: {"id": repo.salvar_meta(con, corpo, int(i))}),
    ("DELETE", rf"/api/metas/{N}", lambda con, corpo, i: repo.apagar_meta(con, int(i))),
    ("POST", rf"/api/metas/{N}/aportes", lambda con, corpo, i: {"aplicado": repo.aportar_meta(con, int(i), corpo)}),

    ("POST", r"/api/compras-planejadas", lambda con, corpo: {"id": repo.salvar_planejada(con, corpo)}),
    ("PUT", rf"/api/compras-planejadas/{N}", lambda con, corpo, i: {"id": repo.salvar_planejada(con, corpo, int(i))}),
    ("DELETE", rf"/api/compras-planejadas/{N}", lambda con, corpo, i: repo.apagar_planejada(con, int(i))),
    ("POST", rf"/api/compras-planejadas/{N}/alternar", lambda con, corpo, i: repo.alternar_planejada(con, int(i))),

    ("POST", r"/api/compras-rapidas", lambda con, corpo: {"id": repo.criar_rapida(con, corpo)}),
    ("PUT", rf"/api/compras-rapidas/{N}", lambda con, corpo, i: repo.atualizar_rapida(con, int(i), corpo)),
    ("DELETE", rf"/api/compras-rapidas/{N}", lambda con, corpo, i: repo.apagar_rapida(con, int(i))),
    ("POST", r"/api/compras-rapidas/finalizar", lambda con, corpo: {"total": repo.finalizar_rapidas(con, corpo)}),

    ("POST", r"/api/migracao/localstorage", lambda con, corpo: {"ignoradas": repo.migrar_localstorage(con, corpo)}),
    ("POST", r"/api/migracao/nada", lambda con, corpo: repo.marcar_sem_migracao(con)),
]
ROTAS = [(m, re.compile(p + r"/?"), f) for m, p, f in ROTAS]


class Manipulador(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(RAIZ), **kwargs)

    # ------------------------------------------------------------ site
    def do_GET(self):
        caminho = self.path.split("?", 1)[0]
        if caminho.startswith("/api/"):
            return self._api("GET")
        if self._arquivo_publico(caminho):
            return super().do_GET()
        self.send_error(404, "Arquivo não encontrado")

    def _arquivo_publico(self, caminho):
        """Confere o arquivo REAL que seria entregue (depois de decodificar %2e%2e, ../ etc.)."""
        if unquote(caminho) in ARQUIVOS_PUBLICOS:
            return True
        destino = Path(self.translate_path(caminho)).resolve()
        return any(destino.is_relative_to(RAIZ / pasta) for pasta in PASTAS_PUBLICAS)

    def do_HEAD(self):
        self.send_error(405)

    def end_headers(self):
        # Sempre buscar a versão nova dos arquivos durante o desenvolvimento.
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def guess_type(self, path):
        if str(path).endswith((".jsx", ".js")):
            return "text/javascript; charset=utf-8"
        return super().guess_type(path)

    # ------------------------------------------------------------- API
    def do_POST(self):
        self._api("POST")

    def do_PUT(self):
        self._api("PUT")

    def do_DELETE(self):
        self._api("DELETE")

    def _api(self, metodo):
        caminho = self.path.split("?", 1)[0]
        for m, padrao, funcao in ROTAS:
            achou = padrao.fullmatch(caminho)
            if achou and m == metodo:
                break
        else:
            return self._json(404, {"erro": "Rota não encontrada."})
        try:
            corpo = self._ler_corpo()
            with transacao() as con:
                resultado = funcao(con, corpo, *achou.groups())
            self._json(200, resultado if resultado is not None else {"ok": True})
        except repo.ErroDeNegocio as e:
            self._json(e.status, {"erro": e.mensagem})
        except (ValueError, KeyError, TypeError) as e:
            self._json(400, {"erro": f"Dados inválidos: {e}"})
        except sqlite3.IntegrityError as e:
            self._json(409, {"erro": f"O banco recusou a operação: {e}"})
        except Exception as e:  # noqa: BLE001 — qualquer outra falha vira 500 com log no terminal
            self.log_error("Erro na API: %r", e)
            self._json(500, {"erro": "Erro interno no servidor."})

    def _ler_corpo(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho == 0:
            return {}
        dados = json.loads(self.rfile.read(tamanho).decode("utf-8"))
        if not isinstance(dados, dict):
            raise ValueError("o corpo precisa ser um objeto JSON")
        return dados

    def _json(self, status, dados):
        conteudo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(conteudo)))
        self.end_headers()
        self.wfile.write(conteudo)
