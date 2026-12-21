"""Configuração por variáveis de ambiente (ou um arquivo .env na raiz, que nunca vai para o Git)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ / "dados"
BANCO_PADRAO = PASTA_DADOS / "meu-dinheiro-v2.db"
HOSTS_LOCAIS = ("localhost", "127.0.0.1")


def carregar_env(arquivo=RAIZ / ".env"):
    """Lê CHAVE=valor do .env sem sobrescrever o que já está no ambiente."""
    if not arquivo.exists():
        return
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if linha and not linha.startswith("#") and "=" in linha:
            chave, valor = linha.split("=", 1)
            os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


@dataclass
class Config:
    url_banco: str = ""
    modo: str = "local"
    hosts_permitidos: tuple = HOSTS_LOCAIS
    tamanho_maximo: int = 1_000_000  # bytes de corpo aceitos num pedido
    dados_iniciais: bool = True       # banco novo recebe os dados de exemplo (como a v1)
    extras: dict = field(default_factory=dict)

    @classmethod
    def do_ambiente(cls):
        carregar_env()
        url = os.environ.get("DATABASE_URL") or f"sqlite:///{BANCO_PADRAO}"
        return cls(url_banco=url, modo=os.environ.get("MODO", "local"))
