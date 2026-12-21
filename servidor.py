import argparse
from pathlib import Path

from backend import banco, pluggy
from backend.rotas import Manipulador, Servidor


def main():
    p = argparse.ArgumentParser(description="Meu Dinheiro: site + API no seu computador.")
    p.add_argument("porta", nargs="?", type=int, default=8080, help="porta (padrão 8080)")
    p.add_argument("--banco", help="usar outro arquivo .db (ex.: um gerado por scripts/seed.py) em vez de dados/meu-dinheiro.db")
    args = p.parse_args()
    if args.banco:
        arquivo = Path(args.banco).resolve()
        banco.PASTA_DADOS = arquivo.parent
        banco.ARQUIVO_BANCO = arquivo
        # credenciais da Pluggy ficam junto do banco escolhido: um banco de teste nunca usa as suas
        pluggy.ARQUIVO_CONFIG = arquivo.parent / "pluggy.json"
    novo = banco.inicializar()
    print(("Banco criado com dados de exemplo em " if novo else "Usando o banco ") + str(banco.ARQUIVO_BANCO))
    # 127.0.0.1: só este computador acessa o servidor.
    servidor = Servidor(("127.0.0.1", args.porta), Manipulador)
    print(f"Meu Dinheiro rodando em http://localhost:{args.porta}  (Ctrl+C para parar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor parado.")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
