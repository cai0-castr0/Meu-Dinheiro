"""Sobe a API v2 com o site:  py -m api [porta] [--banco arquivo.db]

Sem --banco usa DATABASE_URL (do ambiente ou do .env) ou dados/meu-dinheiro-v2.db.
"""
import argparse
import os
from pathlib import Path

import uvicorn


def main():
    p = argparse.ArgumentParser(description="Meu Dinheiro, API v2 (FastAPI) + site.")
    p.add_argument("porta", nargs="?", type=int, default=8080)
    p.add_argument("--banco", help="arquivo SQLite a usar (ex.: um gerado por scripts/seed.py --v2)")
    args = p.parse_args()
    if args.banco:
        os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(args.banco).resolve())
    from .config import Config
    from .main import criar_app, inicializar_banco
    config = Config.do_ambiente()
    novo = inicializar_banco(config)
    print(("Banco criado com dados de exemplo: " if novo else "Usando o banco: ") + config.url_banco.split("@")[-1])
    print(f"Meu Dinheiro (API v2) em http://localhost:{args.porta}  ·  documentação em http://localhost:{args.porta}/docs")
    # 127.0.0.1: só este computador acessa o servidor.
    uvicorn.run(criar_app(config), host="127.0.0.1", port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
