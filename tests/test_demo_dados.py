"""js/data/demo-dados.js (dados da demo do Pages) vem do seed e está em dia com ele."""
import json
import shutil
import subprocess

import gerar_demo
import pytest

from conftest import RAIZ


def test_demo_dados_em_dia_com_o_seed(tmp_path):
    novo = tmp_path / "demo-dados.js"
    gerar_demo.gerar(novo)
    atual = (RAIZ / "js" / "data" / "demo-dados.js").read_text(encoding="utf-8")
    assert novo.read_text(encoding="utf-8") == atual, "rode: py scripts/gerar_demo.py"


DESLOCAR = r"""
const fs = require("fs"), vm = require("vm");
const ctx = { console, window: { location: { search: "", hostname: "localhost" } }, URLSearchParams };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8") + fs.readFileSync(process.argv[2], "utf8") + ";globalThis.__D = Demo; globalThis.__S = DEMO_SEED;", ctx);
const saida = {};
for (const base of process.argv.slice(3)) {
  const [a, m, d] = base.split("-").map(Number);
  saida[base] = ctx.__D.dadosDeExemplo(ctx.__S, new Date(a, m - 1, d));
}
console.log(JSON.stringify(saida));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="precisa de Node (roda no CI)")
def test_datas_deslocadas_continuam_coerentes():
    bases = ["2026-12-21", "2026-12-02", "2027-03-31", "2028-02-29", "2031-07-15"]
    r = subprocess.run(["node", "-e", DESLOCAR, str(RAIZ / "js/data/demo-dados.js"), str(RAIZ / "js/data/demo.js"), *bases],
                       capture_output=True, text=True, check=True, timeout=60)
    todos = json.loads(r.stdout)
    original = todos["2026-12-21"]
    for base, t in todos.items():
        datas = [x["data"] for x in t["transacoes"]]
        assert max(datas) <= base and max(datas)[:7] == base[:7]
        assert min(datas) >= f"{int(base[:4]) - 2}-{base[5:7]}"  # dois anos para trás
        for m in t["metas"]:
            soma = sum(a["valor"] for a in t["aportes_meta"] if a["meta_id"] == m["id"])
            assert m["valor_atual"] == pytest.approx(soma, abs=0.01)
        for c in t["cartoes"]:
            assert 0 <= c["limite_usado"] <= c["limite_total"]
        # o que saiu por cair no futuro foi desfeito no saldo: saldo final - efeito das transações é o mesmo
        for conta in t["contas"]:
            efeito = sum((x["valor"] if x["tipo"] == "income" else -x["valor"]) for x in t["transacoes"] if x["conta_id"] == conta["id"])
            efeito -= sum(a["valor"] for a in t["aportes_meta"] if a["conta_id"] == conta["id"])
            orig = next(c for c in original["contas"] if c["id"] == conta["id"])
            efeito_orig = sum((x["valor"] if x["tipo"] == "income" else -x["valor"]) for x in original["transacoes"] if x["conta_id"] == conta["id"])
            efeito_orig -= sum(a["valor"] for a in original["aportes_meta"] if a["conta_id"] == conta["id"])
            assert conta["saldo"] - efeito == pytest.approx(orig["saldo"] - efeito_orig, abs=0.01)
