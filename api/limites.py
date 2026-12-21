"""Limite de pedidos por IP (MODO=demo), sem dependência externa.

Janela deslizante em memória: guarda o horário dos últimos pedidos de cada IP e recusa
com 429 quem passar do limite. Serve para uma instância só (o caso do plano gratuito);
com várias, o lugar certo seria um Redis. As regras:

- todas as rotas /api: PEDIDOS_POR_MINUTO por IP;
- /api/auth/entrar e /api/auth/cadastro: ENTRADAS_POR_MINUTO por IP (força bruta de senha);
- /api/auth/visitante: VISITANTES_POR_HORA por IP (cada visitante cria ~600 linhas no banco).
"""
import json
import threading
import time
from collections import defaultdict, deque


class Janela:
    def __init__(self, limite, segundos):
        self.limite, self.segundos = limite, segundos
        self._pedidos = defaultdict(deque)
        self._trava = threading.Lock()

    def permitir(self, chave, agora=None):
        """True se ainda cabe; senão, quantos segundos esperar."""
        agora = time.monotonic() if agora is None else agora
        with self._trava:
            fila = self._pedidos[chave]
            while fila and fila[0] <= agora - self.segundos:
                fila.popleft()
            if len(fila) >= self.limite:
                return max(1, int(fila[0] + self.segundos - agora) + 1)
            fila.append(agora)
            if len(self._pedidos) > 50_000:  # não deixa a memória crescer sem fim com IPs que não voltam
                for k in [k for k, f in self._pedidos.items() if not f]:
                    del self._pedidos[k]
            return True


class LimitarPedidos:
    """Middleware ASGI. `ip_de(scope, cabecalhos)` decide de onde vem o pedido."""

    def __init__(self, app, config):
        self.app = app
        self.config = config
        self.geral = Janela(config.pedidos_por_minuto, 60)
        self.entradas = Janela(config.entradas_por_minuto, 60)
        self.visitantes = Janela(config.visitantes_por_hora, 3600)

    def ip_de(self, scope, cab):
        if self.config.confiar_proxy and cab.get("x-forwarded-for"):
            return cab["x-forwarded-for"].split(",")[0].strip()
        cliente = scope.get("client")
        return cliente[0] if cliente else "?"

    async def __call__(self, scope, receive, send):
        caminho = scope.get("path", "") if scope["type"] == "http" else ""
        if not caminho.startswith("/api/") or scope.get("method") == "OPTIONS":
            return await self.app(scope, receive, send)
        cab = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        ip = self.ip_de(scope, cab)
        janelas = [self.geral]
        if caminho in ("/api/auth/entrar", "/api/auth/cadastro"):
            janelas.append(self.entradas)
        elif caminho == "/api/auth/visitante":
            janelas.append(self.visitantes)
        for janela in janelas:
            resultado = janela.permitir(ip)
            if resultado is not True:
                return await _recusar(send, resultado)
        await self.app(scope, receive, send)


async def _recusar(send, espera):
    corpo = json.dumps({"erro": f"Muitos pedidos seguidos. Espere {espera} s e tente de novo."}, ensure_ascii=False).encode()
    await send({"type": "http.response.start", "status": 429,
                "headers": [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(corpo)).encode()),
                            (b"retry-after", str(espera).encode())]})
    await send({"type": "http.response.body", "body": corpo})
