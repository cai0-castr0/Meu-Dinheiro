"""Sobe a API v2 num banco temporário (usado pelo teste no navegador).

    py tests/servidor_teste_v2.py 8099            # MODO=local (uso pessoal)
    py tests/servidor_teste_v2.py 8096 --demo     # MODO=demo (login e visitante), segredo só de teste
    py tests/servidor_teste_v2.py 8095 --url=postgresql+psycopg://...   # um banco de teste já criado (vazio)
"""
import secrets
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

import uvicorn  # noqa: E402

from api.config import Config  # noqa: E402
from api.main import criar_app, inicializar_banco  # noqa: E402

pasta = Path(tempfile.mkdtemp(prefix="meu-dinheiro-e2e-v2-"))
demo = "--demo" in sys.argv
url = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--url=")), f"sqlite:///{pasta / 'v2.db'}")
config = Config(url_banco=url, modo="demo" if demo else "local",
                jwt_segredo=secrets.token_urlsafe(48) if demo else "")
inicializar_banco(config)
argumentos = [a for a in sys.argv[1:] if not a.startswith("--")]
porta = int(argumentos[0]) if argumentos else 8099
servidor = uvicorn.Server(uvicorn.Config(criar_app(config), host="127.0.0.1", port=porta, log_level="warning"))
fio = threading.Thread(target=servidor.run, daemon=True)
fio.start()
while not servidor.started:
    time.sleep(0.05)
print("pronto", flush=True)
try:
    fio.join()
except KeyboardInterrupt:
    pass
finally:
    shutil.rmtree(pasta, ignore_errors=True)
