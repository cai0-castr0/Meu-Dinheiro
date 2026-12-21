"""Ferramentas do CI: a trava de dados/ e o selo de cobertura."""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import checar_dados
import selo_cobertura


def test_trava_recusa_dados_bancos_e_env():
    assert checar_dados.proibidos(["dados/meu-dinheiro.db", "dados/.gitkeep", "./dados/x.json", "dados\\y.txt"]) == [
        "dados/meu-dinheiro.db", "dados/x.json", "dados/y.txt"]
    assert checar_dados.proibidos(["outro/banco.sqlite3", "a.db-wal", ".env", "api/.env.local"]) == [
        "outro/banco.sqlite3", "a.db-wal", ".env", "api/.env.local"]
    assert checar_dados.proibidos([".env.example", "README.md", "api/db.py", "docs/dados.md"]) == []


def test_trava_retorna_erro_so_com_arquivo_proibido(capsys):
    assert checar_dados.main(["README.md"]) == 0
    assert checar_dados.main(["dados/meu-dinheiro.db"]) == 1
    assert "dados/meu-dinheiro.db" in capsys.readouterr().out


def test_repositorio_nao_rastreia_nada_proibido():
    assert checar_dados.main([]) == 0


def test_selo_de_cobertura(tmp_path):
    xml = tmp_path / "coverage.xml"
    xml.write_text('<?xml version="1.0" ?><coverage line-rate="0.9132"></coverage>', encoding="utf-8")
    svg = tmp_path / "selo.svg"
    assert round(selo_cobertura.main(str(xml), str(svg)), 2) == 91.32
    texto = svg.read_text(encoding="utf-8")
    assert texto.startswith("<svg") and "cobertura: 91%" in texto and "#2ea44f" in texto
    assert selo_cobertura.cor(50) == "#e05d44" and selo_cobertura.cor(80) == "#97ca00"
