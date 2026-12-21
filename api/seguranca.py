"""Middleware ASGI com as proteções HTTP da v1 (backend/rotas.py)."""
import json
from urllib.parse import unquote


async def _responder(send, status, mensagem):
    corpo = json.dumps({"erro": mensagem}, ensure_ascii=False).encode("utf-8")
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(corpo)).encode()),
                            (b"connection", b"close")]})
    await send({"type": "http.response.body", "body": corpo})


class ProtecoesHttp:
    """Host, Origin, Content-Type e tamanho do corpo, antes de qualquer rota."""

    def __init__(self, app, hosts, tamanho_maximo, origens=()):
        self.app = app
        self.hosts = tuple(h.lower() for h in hosts)
        self.tamanho_maximo = tamanho_maximo
        self.origens = tuple(o.lower().rstrip("/") for o in origens)  # sites de fora aceitos (CORS, MODO=demo)

    def _host_ok(self, host):
        nome = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
        return nome in self.hosts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        cab = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        caminho = scope.get("path", "")
        metodo = scope.get("method", "GET")
        if not self._host_ok(cab.get("host", "").strip().lower()):
            return await _responder(send, 421, "Host não permitido.")
        if "\x00" in unquote(caminho) or "\x00" in caminho:
            return await _responder(send, 404, "Arquivo não encontrado.")
        if caminho.startswith("/api/") and metodo not in ("GET", "HEAD", "OPTIONS"):
            origem = cab.get("origin")
            if origem is not None and not self._origem_ok(origem.strip().lower(), cab.get("host", "")):
                return await _responder(send, 403, "Pedido vindo de outro site recusado.")
            bruto = cab.get("content-length")
            if bruto is not None:
                if not bruto.isdigit():
                    return await _responder(send, 400, "Content-Length inválido.")
                if int(bruto) > self.tamanho_maximo:
                    return await _responder(send, 413, "Pedido grande demais.")
            tem_corpo = (bruto is not None and int(bruto) > 0) or "transfer-encoding" in cab
            tipo = cab.get("content-type", "").split(";", 1)[0].strip().lower()
            if tem_corpo and tipo != "application/json":
                return await _responder(send, 415, "O corpo precisa ser JSON (Content-Type: application/json).")
            if bruto is None and tem_corpo:
                # corpo sem Content-Length (chunked): lê aqui, até o limite, antes de a rota ver
                corpo = b""
                while True:
                    mensagem = await receive()
                    if mensagem["type"] != "http.request":
                        break
                    corpo += mensagem.get("body", b"")
                    if len(corpo) > self.tamanho_maximo:
                        return await _responder(send, 413, "Pedido grande demais.")
                    if not mensagem.get("more_body"):
                        break
                receive = self._repetir(corpo)

        async def enviar(mensagem):
            if mensagem["type"] == "http.response.start":
                cabecalhos = list(mensagem.get("headers", []))
                cabecalhos += [(b"x-content-type-options", b"nosniff"), (b"x-frame-options", b"DENY"),
                               (b"referrer-policy", b"no-referrer"), (b"cache-control", b"no-store")]
                mensagem = {**mensagem, "headers": cabecalhos}
            await send(mensagem)

        await self.app(scope, receive, enviar)

    def _origem_ok(self, origem, host):
        host = host.strip().lower()
        if origem in self.origens or origem in (f"http://{host}", f"https://{host}"):  # o próprio site ou um liberado
            return True
        porta = host.rsplit(":", 1)[1] if ":" in host else ""
        return any(origem == f"http://{h}" + (f":{porta}" if porta else "") for h in self.hosts)

    @staticmethod
    def _repetir(corpo):
        enviado = False

        async def receber():
            nonlocal enviado
            if enviado:
                return {"type": "http.disconnect"}
            enviado = True
            return {"type": "http.request", "body": corpo, "more_body": False}
        return receber
