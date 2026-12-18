"""Inicia o Meu Dinheiro: cria/abre o banco SQLite e sobe o site com a API.

Uso, dentro desta pasta:
    py servidor.py          (ou: python servidor.py)
    py servidor.py 8080     (outra porta)

Depois abra http://localhost:8000 no navegador. Ctrl+C para parar.
"""
import sys
from http.server import ThreadingHTTPServer

from backend.banco import ARQUIVO_BANCO, inicializar
from backend.rotas import Manipulador


def main():
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    novo = inicializar()
    print(("Banco criado com dados de exemplo em " if novo else "Usando o banco ") + str(ARQUIVO_BANCO))
    # 127.0.0.1: só este computador acessa o servidor.
    servidor = ThreadingHTTPServer(("127.0.0.1", porta), Manipulador)
    print(f"Meu Dinheiro rodando em http://localhost:{porta}  (Ctrl+C para parar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor parado.")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
