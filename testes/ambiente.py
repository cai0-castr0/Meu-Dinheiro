"""Prepara um banco SQLite novo numa pasta temporária, para os testes nunca
tocarem em dados/meu-dinheiro.db (o banco de verdade)."""
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from backend import banco, pluggy  # noqa: E402


def banco_temporario():
    """Aponta o backend para uma pasta temporária e cria o banco com os dados de exemplo.
    Devolve a pasta (apague com limpar(pasta) no fim)."""
    pasta = Path(tempfile.mkdtemp(prefix="meu-dinheiro-teste-"))
    banco.PASTA_DADOS = pasta
    banco.ARQUIVO_BANCO = pasta / "meu-dinheiro.db"
    pluggy.ARQUIVO_CONFIG = pasta / "pluggy.json"
    banco.inicializar()
    return pasta


def limpar(pasta):
    shutil.rmtree(pasta, ignore_errors=True)
