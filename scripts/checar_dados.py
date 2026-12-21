"""Recusa no git o que pode ter dado pessoal: qualquer arquivo em dados/ (exceto dados/.gitkeep),
bancos SQLite em qualquer pasta e o .env (segredos).

Sem argumentos, confere tudo o que o git já rastreia (usado no CI).
Com nomes de arquivo (como o pre-commit chama), confere só esses.
"""

import subprocess
import sys

PERMITIDOS = {"dados/.gitkeep"}
BANCOS = (".db", ".sqlite", ".sqlite3", ".db-wal", ".db-shm", ".db-journal")


def proibido(arquivo: str) -> bool:
    if arquivo in PERMITIDOS:
        return False
    nome = arquivo.rsplit("/", 1)[-1]
    return arquivo.startswith("dados/") or nome.endswith(BANCOS) or nome == ".env" or (nome.startswith(".env.") and nome != ".env.example")


def proibidos(arquivos):
    return [a for a in (x.replace("\\", "/").removeprefix("./") for x in arquivos) if proibido(a)]


def main(argv):
    arquivos = argv or subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.splitlines()
    ruins = proibidos(arquivos)
    if ruins:
        print("Bloqueado: estes arquivos podem ter dados pessoais ou segredos e não vão para o git:")
        for a in ruins:
            print("  -", a)
        print("Tire do commit com:  git restore --staged <arquivo>")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
