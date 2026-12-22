"""Gera js/data/demo-dados.js, os dados fictícios da demonstração (GitHub Pages).

    py scripts/gerar_demo.py

Usa o mesmo seed dos testes (scripts/seed.py --v2), com semente e data fixas, então
rodar de novo dá o mesmo arquivo. O arquivo leva duas coisas:

- `esquema`: os CREATE TABLE/INDEX do banco da API v2, lidos do banco que o Alembic
  criou. A demo roda esse mesmo SQL no SQLite do navegador (sql.js), então as tabelas,
  as colunas e as restrições (CHECK, chaves estrangeiras, UNIQUE) são as mesmas da API.
- `tabelas`: as linhas, do jeito que estão gravadas no SQLite (valores em centavos).

No navegador, js/data/demo.js desloca as datas para que o último mês dos dados seja
sempre o mês em que a demo é aberta.
"""
import json
import sqlite3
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

# ordem de inserção: quem é referenciado (chave estrangeira) vem antes
TABELAS = ("usuarios", "configuracao", "categorias", "contas", "cartoes", "metas", "transacoes", "aportes_meta", "pagamentos_fatura",
           "compras_planejadas", "compras_rapidas", "sincronizacoes", "transacoes_ignoradas")
FORA_DO_ESQUEMA = ("alembic_version", "sqlite_sequence")


def ler_banco(caminho):
    """(esquema, tabelas, seq) de um banco v2."""
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    try:
        # tabelas na ordem de criação; índices depois, por nome (a ordem em que o SQLAlchemy cria varia)
        esquema = [r["sql"] for r in con.execute(
            "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL ORDER BY type = 'index', "
            "CASE WHEN type = 'index' THEN name END, rowid") if r["name"] not in FORA_DO_ESQUEMA]
        tabelas = {n: [dict(r) for r in con.execute(f"SELECT * FROM {n} ORDER BY rowid")] for n in TABELAS}
        seq = {r["name"]: r["seq"] for r in con.execute("SELECT name, seq FROM sqlite_sequence ORDER BY name")}
        return esquema, tabelas, seq
    finally:
        con.close()


def gerar(destino=DESTINO):
    with tempfile.TemporaryDirectory() as pasta:
        banco = Path(pasta) / "demo.db"
        seed.gerar_v2(banco, semente=SEMENTE, anos=ANOS, hoje=HOJE)
        esquema, tabelas, seq = ler_banco(banco)
    # a configuração da demo é só esta (o resto descreve o banco temporário do seed)
    tabelas["configuracao"] = [{"usuario_id": 1, "chave": "migrado_localstorage", "valor": "demo"}]
    for u in tabelas["usuarios"]:  # a data em que a migração rodou mudaria o arquivo a cada vez
        u["criado_em"] = f"{HOJE.isoformat()} 00:00:00.000000"
    js = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
    linhas = [
        "/* Gerado por scripts/gerar_demo.py a partir de scripts/seed.py --v2. Não edite à mão.",
        f"   Dados fictícios: semente {SEMENTE}, {ANOS} anos até {HOJE.isoformat()}. Valores em centavos. */",
        "const DEMO_SEED = {",
        f'  "hoje": "{HOJE.isoformat()}",',
        '  "esquema": [',
    ]
    linhas += [f"    {js(sql)}" + ("," if i < len(esquema) - 1 else "") for i, sql in enumerate(esquema)]
    linhas += ["  ],", f'  "seq": {js(seq)},', '  "tabelas": {']
    for i, nome in enumerate(TABELAS):
        linhas.append(f'    "{nome}": [')
        for j, linha in enumerate(tabelas[nome]):
            linhas.append("      " + js(linha) + ("," if j < len(tabelas[nome]) - 1 else ""))
        linhas.append("    ]" + ("," if i < len(TABELAS) - 1 else ""))
    linhas += ["  }", "};", ""]
    Path(destino).write_text("\n".join(linhas), encoding="utf-8")
    return tabelas


if __name__ == "__main__":
    t = gerar()
    print(f"{DESTINO.relative_to(RAIZ)}: {len(t['transacoes'])} transações, {len(t['contas'])} contas")
