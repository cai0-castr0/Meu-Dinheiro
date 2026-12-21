"""Configuração por variáveis de ambiente (ou um arquivo .env na raiz, que nunca vai para o Git).

Dois modos (MODO):
- local (padrão): uso pessoal, um usuário só (o "local"), sem login, só em localhost.
- demo: vários usuários, login com JWT, "Entrar como visitante", limites de pedidos e
  CORS para o site do GitHub Pages. É o que sobe no `docker compose up`.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ / "dados"
BANCO_PADRAO = PASTA_DADOS / "meu-dinheiro-v2.db"
HOSTS_LOCAIS = ("localhost", "127.0.0.1")
MODOS = ("local", "demo")
SEGREDO_MINIMO = 32  # caracteres
SEGREDO_EXEMPLO = "troque-isto"  # o .env.example traz esse começo; a API recusa subir com ele


class ErroConfig(Exception):
    pass


def carregar_env(arquivo=RAIZ / ".env"):
    """Lê CHAVE=valor do .env sem sobrescrever o que já está no ambiente."""
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


def _lista(valor, padrao=()):
    itens = tuple(v.strip() for v in (valor or "").split(",") if v.strip())
    return itens or tuple(padrao)


def _inteiro(nome, padrao):
    bruto = os.environ.get(nome)
    try:
        return int(bruto) if bruto not in (None, "") else padrao
    except ValueError:
        raise ErroConfig(f"{nome} precisa ser um número inteiro (veio {bruto!r}).") from None


@dataclass
class Config:
    url_banco: str = ""
    modo: str = "local"
    hosts_permitidos: tuple = HOSTS_LOCAIS
    tamanho_maximo: int = 1_000_000  # bytes de corpo aceitos num pedido
    dados_iniciais: bool = True       # banco novo recebe os dados de exemplo (como a v1)
    # ---- só no MODO=demo
    jwt_segredo: str = ""
    jwt_minutos: int = 60             # validade do token de quem tem conta
    visitante_horas: int = 24         # o visitante (e tudo o que ele criou) some depois disso
    limite_visitantes: int = 200      # visitantes ativos ao mesmo tempo (protege o banco gratuito)
    cors_origens: tuple = ()          # ex.: ("https://cai0-castr0.github.io",)
    pedidos_por_minuto: int = 240     # por IP, em todas as rotas /api
    entradas_por_minuto: int = 10     # por IP, em /api/auth/* (força bruta de senha)
    visitantes_por_hora: int = 10     # por IP
    limpeza_minutos: int = 30         # de quanto em quanto tempo apaga visitantes vencidos
    confiar_proxy: bool = False       # usar X-Forwarded-For (só atrás de um proxy seu, como o do Render)
    extras: dict = field(default_factory=dict)

    @property
    def demo(self):
        return self.modo == "demo"

    def validar(self):
        if self.modo not in MODOS:
            raise ErroConfig(f"MODO precisa ser 'local' ou 'demo' (veio {self.modo!r}).")
        if self.demo:
            if len(self.jwt_segredo) < SEGREDO_MINIMO or self.jwt_segredo.startswith(SEGREDO_EXEMPLO):
                raise ErroConfig(f"No MODO=demo, defina JWT_SEGREDO no .env com pelo menos {SEGREDO_MINIMO} caracteres "
                                 "aleatórios: py -c \"import secrets; print(secrets.token_urlsafe(48))\"")
            if self.jwt_minutos < 1 or self.visitante_horas < 1:
                raise ErroConfig("JWT_MINUTOS e VISITANTE_HORAS precisam ser pelo menos 1.")
        return self

    @classmethod
    def do_ambiente(cls):
        carregar_env()
        url = os.environ.get("DATABASE_URL") or f"sqlite:///{BANCO_PADRAO}"
        modo = os.environ.get("MODO", "local").strip().lower()
        return cls(
            url_banco=url, modo=modo,
            hosts_permitidos=_lista(os.environ.get("HOSTS_PERMITIDOS"), HOSTS_LOCAIS),
            jwt_segredo=os.environ.get("JWT_SEGREDO", ""),
            jwt_minutos=_inteiro("JWT_MINUTOS", 60),
            visitante_horas=_inteiro("VISITANTE_HORAS", 24),
            limite_visitantes=_inteiro("LIMITE_VISITANTES", 200),
            cors_origens=_lista(os.environ.get("CORS_ORIGENS")),
            pedidos_por_minuto=_inteiro("PEDIDOS_POR_MINUTO", 240),
            entradas_por_minuto=_inteiro("ENTRADAS_POR_MINUTO", 10),
            visitantes_por_hora=_inteiro("VISITANTES_POR_HORA", 10),
            limpeza_minutos=_inteiro("LIMPEZA_MINUTOS", 30),
            confiar_proxy=os.environ.get("CONFIAR_PROXY", "").strip().lower() in ("1", "sim", "true"),
        ).validar()
