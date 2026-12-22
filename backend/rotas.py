"""Servidor HTTP: entrega o site (index.html, css/, js/) e responde a API em /api/...

Só os arquivos do site são servidos. A pasta dados/ (o banco) e o código
Python ficam inacessíveis pelo navegador, então o usuário não consegue baixar o
banco nem exportar os dados por aqui.

Proteções da API (o servidor roda no computador da pessoa, mas o navegador dela
também visita outros sites):
- Host precisa ser localhost/127.0.0.1 na porta do servidor (bloqueia DNS rebinding);
- se o navegador manda Origin, ele precisa ser o próprio painel (bloqueia outro
  site de gravar aqui com um formulário ou fetch "simples");
- corpo só em JSON (Content-Type application/json) e com no máximo 1 MB;
- cada conexão tem tempo limite, para um pedido incompleto não prender o servidor.
"""
import json
import re
import socket
import sqlite3
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

from . import pluggy, sincronizacao
from . import repositorio as repo
from .banco import RAIZ, transacao

# Caminhos públicos do site. Qualquer outro arquivo responde 404.
ARQUIVOS_PUBLICOS = {"/", "/index.html", "/favicon.ico"}
PASTAS_PUBLICAS = ("css", "js")

N = r"(\d{1,15})"  # um id numérico na URL (mais dígitos que isso não existe no banco)
TAMANHO_MAXIMO = 1_000_000  # bytes de corpo aceitos num pedido
HOSTS_LOCAIS = ("localhost", "127.0.0.1")

# (método, padrão da URL, função). A função recebe (con, corpo, *grupos_da_url).
ROTAS = [
    ("GET", r"/api/estado", lambda con, corpo: repo.estado(con)),

    ("POST", r"/api/contas", lambda con, corpo: {"id": repo.salvar_conta(con, corpo)}),
    ("PUT", rf"/api/contas/{N}", lambda con, corpo, i: {"id": repo.salvar_conta(con, corpo, int(i))}),
    ("DELETE", rf"/api/contas/{N}", lambda con, corpo, i: repo.apagar_conta(con, int(i))),

    ("POST", r"/api/cartoes", lambda con, corpo: {"id": repo.salvar_cartao(con, corpo)}),
    ("PUT", rf"/api/cartoes/{N}", lambda con, corpo, i: {"id": repo.salvar_cartao(con, corpo, int(i))}),
    ("DELETE", rf"/api/cartoes/{N}", lambda con, corpo, i: repo.apagar_cartao(con, int(i))),
    ("POST", rf"/api/cartoes/{N}/pagamentos", lambda con, corpo, i: {"id": repo.pagar_fatura(con, int(i), corpo)}),
    ("DELETE", rf"/api/cartoes/{N}/pagamentos/{N}", lambda con, corpo, i, p: repo.desfazer_pagamento(con, int(i), int(p))),

    ("PUT", r"/api/categorias/([a-z0-9_]+)", lambda con, corpo, chave: repo.atualizar_limite_categoria(con, chave, corpo)),

    ("POST", r"/api/transacoes", lambda con, corpo: {"id": repo.criar_transacao(con, corpo)}),
    ("PUT", rf"/api/transacoes/{N}", lambda con, corpo, i: {"id": repo.atualizar_transacao(con, int(i), corpo)}),
    ("DELETE", rf"/api/transacoes/{N}", lambda con, corpo, i: repo.apagar_transacao(con, int(i))),

    ("POST", r"/api/metas", lambda con, corpo: {"id": repo.salvar_meta(con, corpo)}),
    ("PUT", rf"/api/metas/{N}", lambda con, corpo, i: {"id": repo.salvar_meta(con, corpo, int(i))}),
    ("DELETE", rf"/api/metas/{N}", lambda con, corpo, i: {"devolvido": repo.apagar_meta(con, int(i))}),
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

    # Sincronização com os bancos: a busca na Pluggy (lenta, pela internet) roda ANTES
    # da transação SQL, em _buscar_nos_bancos; só a gravação entra na fila do banco.
    ("POST", r"/api/sincronizar", lambda con, corpo: sincronizacao.gravar(con, corpo)),
]
ROTAS = [(m, re.compile(p + r"/?"), f) for m, p, f in ROTAS]


def _buscar_nos_bancos(corpo):
    with transacao(escrita=False) as con:
        desde = sincronizacao.data_inicial(con)
    try:
        return pluggy.coletar(desde)
    except pluggy.ErroPluggy as e:
        raise repo.ErroDeNegocio(str(e), 502)


# Rotas que precisam preparar algo fora da transação. O resultado vira o "corpo" da rota.
PREPAROS = {"/api/sincronizar": _buscar_nos_bancos}


def _achar_rota(metodo, caminho):
    for m, padrao, funcao in ROTAS:
        achou = padrao.fullmatch(caminho)
        if achou and m == metodo:
            return funcao, achou.groups()
    return None


def _registrar_no_terminal(formato, *args):
    print(formato % args, file=sys.stderr)


def atender(metodo, caminho, corpo, registrar=_registrar_no_terminal):
    """Executa uma rota da API com o corpo já lido (um dict). Devolve (status, resposta).

    Fica separado do servidor HTTP para os testes (tests/) chamarem a API direto."""
    rota = _achar_rota(metodo, caminho)
    if rota is None:
        return 404, {"erro": "Rota não encontrada."}
    funcao, grupos = rota
    try:
        preparo = PREPAROS.get(caminho.rstrip("/"))
        if preparo is not None:
            corpo = preparo(corpo)
        with transacao(escrita=metodo != "GET") as con:
            resultado = funcao(con, corpo, *grupos)
        return 200, resultado if resultado is not None else {"ok": True}
    except repo.ErroDeNegocio as e:
        return e.status, {"erro": e.mensagem}
    except (ValueError, KeyError, TypeError) as e:
        registrar("Dados recusados: %r", e)
        return 400, {"erro": "Dados inválidos."}
    except sqlite3.IntegrityError as e:
        registrar("Banco recusou: %r", e)
        return 409, {"erro": "O banco recusou a operação porque os dados não batem com os registros existentes."}
    except Exception as e:  # noqa: BLE001 — qualquer outra falha vira 500 com log no terminal
        registrar("Erro na API: %r", e)
        return 500, {"erro": "Erro interno no servidor."}


class ErroHttp(Exception):
    def __init__(self, status, mensagem):
        super().__init__(mensagem)
        self.status = status
        self.mensagem = mensagem


class Manipulador(SimpleHTTPRequestHandler):
    timeout = 20  # segundos sem receber nada até a conexão ser fechada

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(RAIZ), **kwargs)

    # ------------------------------------------------------------ proteções
    def _porta(self):
        return self.server.server_address[1]

    def _host_valido(self):
        host = (self.headers.get("Host") or "").strip().lower()
        return host in {f"{h}:{self._porta()}" for h in HOSTS_LOCAIS}

    def _origem_valida(self):
        origem = self.headers.get("Origin")
        if origem is None:
            return True  # pedido que não veio de uma página (ex.: um script local)
        return origem.strip().lower() in {f"http://{h}:{self._porta()}" for h in HOSTS_LOCAIS}

    # ------------------------------------------------------------ site
    def do_GET(self):
        if not self._host_valido():
            return self.send_error(421, "Host não permitido")
        caminho = self.path.split("?", 1)[0]
        if caminho.startswith("/api/"):
            return self._api("GET")
        if self._arquivo_publico(caminho):
            return super().do_GET()
        self.send_error(404, "Arquivo não encontrado")

    def _arquivo_publico(self, caminho):
        """Confere o arquivo REAL que seria entregue (depois de decodificar %2e%2e, ../ etc.)."""
        try:
            if "\x00" in unquote(caminho):  # %00 no caminho: nunca é um arquivo do site
                return False
            if unquote(caminho) in ARQUIVOS_PUBLICOS:
                return True
            destino = Path(self.translate_path(caminho)).resolve()
        except (ValueError, OSError):  # ex.: %00 no caminho
            return False
        return any(destino.is_relative_to(RAIZ / pasta) for pasta in PASTAS_PUBLICAS)

    def list_directory(self, path):
        """Sem listagem de pastas: /js/ responde 404 em vez de mostrar os arquivos."""
        self.send_error(404, "Arquivo não encontrado")
        return None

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
        if not self._host_valido():
            return self._json(421, {"erro": "Host não permitido."})
        if not self._origem_valida():
            return self._json(403, {"erro": "Pedido vindo de outro site recusado."})
        caminho = self.path.split("?", 1)[0]
        if _achar_rota(metodo, caminho) is None:
            return self._json(404, {"erro": "Rota não encontrada."})
        try:
            corpo = self._ler_corpo()
        except ErroHttp as e:
            self.close_connection = True  # o resto do corpo (se houver) não foi lido
            return self._json(e.status, {"erro": e.mensagem})
        except (socket.timeout, TimeoutError):
            self.close_connection = True
            return self._json(408, {"erro": "O pedido chegou incompleto."})
        self._json(*atender(metodo, caminho, corpo, registrar=self.log_error))

    def _ler_corpo(self):
        bruto = self.headers.get("Content-Length") or "0"
        if not bruto.isdigit():
            raise ErroHttp(400, "Content-Length inválido.")
        tamanho = int(bruto)
        if tamanho > TAMANHO_MAXIMO:
            raise ErroHttp(413, "Pedido grande demais.")
        if tamanho == 0:
            return {}
        tipo = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if tipo != "application/json":
            raise ErroHttp(415, "O corpo precisa ser JSON (Content-Type: application/json).")
        conteudo = self.rfile.read(tamanho)
        if len(conteudo) < tamanho:
            raise ErroHttp(400, "O pedido chegou incompleto.")
        try:
            dados = json.loads(conteudo.decode("utf-8"), parse_constant=_recusar_constante)
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ErroHttp(400, "O corpo do pedido não é um JSON válido.")
        if not isinstance(dados, dict):
            raise ErroHttp(400, "O corpo do pedido precisa ser um objeto JSON.")
        return dados

    def _json(self, status, dados):
        # allow_nan=False: nunca devolver NaN/Infinity, que o navegador não consegue ler.
        conteudo = json.dumps(dados, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(conteudo)))
        self.end_headers()
        self.wfile.write(conteudo)


def _recusar_constante(nome):
    """NaN, Infinity e -Infinity não são JSON de verdade: recusar em vez de virar número."""
    raise ErroHttp(400, f"Valor inválido no JSON: {nome}.")


class Servidor(ThreadingHTTPServer):
    """Servidor com uma thread por pedido.

    request_queue_size: quantas conexões podem esperar na fila do sistema. O padrão
    do Python é 5; com mais pedidos chegando juntos, o sistema recusava as conexões
    que sobravam (o teste de estresse com 40 pedidos simultâneos achou isso)."""
    request_queue_size = 128
    daemon_threads = True
