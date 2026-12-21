"""Sobe o servidor do Meu Dinheiro num banco temporário (usado pelo teste no navegador).

    py testes/servidor_teste.py 8099
"""
import sys

import ambiente

pasta = ambiente.banco_temporario()

from backend.rotas import Manipulador, Servidor  # noqa: E402

porta = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
servidor = Servidor(("127.0.0.1", porta), Manipulador)
Manipulador.log_message = lambda *a: None
print("pronto", flush=True)
try:
    servidor.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    servidor.server_close()
    ambiente.limpar(pasta)
