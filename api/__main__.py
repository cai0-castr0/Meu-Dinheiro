"""Sobe a API v2 com o site:  py -m api [porta] [--banco arquivo.db] [--host 0.0.0.0]

Sem --banco usa DATABASE_URL (do ambiente ou do .env) ou dados/meu-dinheiro-v2.db.
--host só é preciso dentro do Docker; no uso pessoal fica 127.0.0.1 (só este computador).
"""
import argparse
import os
from pathlib import Path

import uvicorn


def main():
    p = argparse.ArgumentParser(description="Meu Dinheiro, API v2 (FastAPI) + site.")
    p.add_argument("porta", nargs="?", type=int, default=8080)
    p.add_argument("--banco", help="arquivo SQLite a usar (ex.: um gerado por scripts/seed.py --v2)")
    p.add_argument("--host", default="127.0.0.1", help="endereço onde escutar (padrão 127.0.0.1)")
    args = p.parse_args()
    if args.banco:
        os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(args.banco).resolve())
    from .config import Config, ErroConfig
    from .main import criar_app, inicializar_banco
    try:
        config = Config.do_ambiente()
    except ErroConfig as erro:
        raise SystemExit(f"Configuração inválida: {erro}") from erro
    novo = inicializar_banco(config)
    if config.demo:
        print("Banco pronto (MODO=demo: cada conta e cada visitante têm os próprios dados): " + config.url_banco.split("@")[-1])
    else:
        print(("Banco criado com dados de exemplo: " if novo else "Usando o banco: ") + config.url_banco.split("@")[-1])
    print(f"Meu Dinheiro (API v2, MODO={config.modo}) em http://localhost:{args.porta}  ·  "
          f"documentação em http://localhost:{args.porta}/docs", flush=True)
    uvicorn.run(criar_app(config), host=args.host, port=args.porta, log_level="warning")


if __name__ == "__main__":
    main()
