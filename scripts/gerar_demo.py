"""Gera js/data/demo-dados.js, os dados fictícios da demonstração (GitHub Pages).

    py scripts/gerar_demo.py

Usa o mesmo seed dos testes (scripts/seed.py), com semente e data fixas, então
rodar de novo dá o mesmo arquivo. No navegador, js/data/demo.js desloca as datas
para que o último mês dos dados seja sempre o mês em que a demo é aberta.
"""
import json
import sys
import tempfile
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))

import seed  # noqa: E402

SEMENTE = 2026
ANOS = 2
HOJE = date(2026, 12, 21)
DESTINO = RAIZ / "js" / "data" / "demo-dados.js"


def gerar(destino=DESTINO):
    with tempfile.TemporaryDirectory() as pasta:
        banco = Path(pasta) / "demo.db"
        seed.gerar(banco, semente=SEMENTE, anos=ANOS, hoje=HOJE)
        tabelas = seed.exportar_json(banco, Path(pasta) / "demo.json")
    linhas = [
        "/* Gerado por scripts/gerar_demo.py a partir de scripts/seed.py. Não edite à mão.",
        f"   Dados fictícios: semente {SEMENTE}, {ANOS} anos até {HOJE.isoformat()}. */",
        "const DEMO_SEED = {",
        f'  "hoje": "{HOJE.isoformat()}",',
        '  "tabelas": {',
    ]
    nomes = list(tabelas)
    for i, nome in enumerate(nomes):
        linhas.append(f'    "{nome}": [')
        for j, linha in enumerate(tabelas[nome]):
            virgula = "," if j < len(tabelas[nome]) - 1 else ""
            linhas.append("      " + json.dumps(linha, ensure_ascii=False, separators=(",", ":")) + virgula)
        linhas.append("    ]" + ("," if i < len(nomes) - 1 else ""))
    linhas += ["  }", "};", ""]
    Path(destino).write_text("\n".join(linhas), encoding="utf-8")
    return tabelas


if __name__ == "__main__":
    t = gerar()
    print(f"{DESTINO.relative_to(RAIZ)}: {len(t['transacoes'])} transações, {len(t['contas'])} contas")
