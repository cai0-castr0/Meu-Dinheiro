"""servidor.py --banco: abre outro arquivo e nunca cria nada em dados/."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

from conftest import RAIZ


def _porta_livre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_servidor_com_outro_banco(tmp_path):
    arquivo = tmp_path / "outro.db"
    porta = _porta_livre()
    proc = subprocess.Popen([sys.executable, str(RAIZ / "servidor.py"), str(porta), "--banco", str(arquivo)],
                            cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env={**os.environ, "PYTHONUNBUFFERED": "1"})  # o terminate() não espera o print sair do buffer
    try:
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{porta}/api/estado", timeout=2) as r:
                    estado = json.loads(r.read())
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("servidor não subiu")
        assert estado["contas"], "banco novo recebe os dados de exemplo"
        assert arquivo.exists()
    finally:
        proc.terminate()
        saida = proc.communicate(timeout=10)[0]
    assert str(arquivo) in saida
