"""js/data/demo-dados.js (dados da demo do Pages) vem do seed e está em dia com ele."""
import json
import shutil
import subprocess

import gerar_demo
import pytest
from conftest import RAIZ, SEM_TRAVA_DO_NODE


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

# abre o banco da demo de verdade (sql.js) e devolve o /estado e as tabelas
ABRIR = r"""
const fs = require("fs"), vm = require("vm");
const ctx = { console, setTimeout, URLSearchParams, initSqlJs: require("sql.js") };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8") + fs.readFileSync(process.argv[2], "utf8") + ";globalThis.__D = Demo;", ctx);
ctx.__D.iniciar().then(() => {
  const estado = ctx.__D.atender("GET", "/estado").corpo;
  const apagar = ctx.__D.atender("DELETE", "/metas/" + estado.metas[0].id).corpo;
  console.log(JSON.stringify({ estado, tabelas: ctx.__D.tabelas(), apagarSemConfirmar: apagar }));
});
"""


def _node(script, *args):
    r = subprocess.run(["node", SEM_TRAVA_DO_NODE, "-e", script, str(RAIZ / "js/data/demo-dados.js"), str(RAIZ / "js/data/demo.js"), *args],
                       capture_output=True, text=True, timeout=60, cwd=RAIZ)
    if r.returncode != 0 and "Cannot find module 'sql.js'" in r.stderr:
        pytest.skip("precisa do pacote sql.js (npm install sql.js ou NODE_PATH)")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _efeito(t, conta_id):
    efeito = sum((x["valor_centavos"] if x["tipo"] == "income" else -x["valor_centavos"])
                 for x in t["transacoes"] if x["conta_id"] == conta_id and not x["externo_id"])
    return efeito - sum(x["valor_centavos"] for x in t["aportes_meta"] + t["pagamentos_fatura"] if x["conta_id"] == conta_id)


@pytest.mark.skipif(shutil.which("node") is None, reason="precisa de Node (roda no CI)")
def test_datas_deslocadas_continuam_coerentes():
    bases = ["2026-12-21", "2026-12-02", "2027-03-31", "2028-02-29", "2031-07-15"]
    todos = _node(DESLOCAR, *bases)
    for base, t in todos.items():
        datas = [x["data"] for x in t["transacoes"]]
        assert max(datas) <= base and max(datas)[:7] == base[:7]
        assert min(datas) >= f"{int(base[:4]) - 2}-{base[5:7]}"  # dois anos para trás
        assert all(x["data"] <= base for x in t["aportes_meta"] + t["pagamentos_fatura"])
        for m in t["metas"]:
            assert sum(a["valor_centavos"] for a in t["aportes_meta"] if a["meta_id"] == m["id"]) <= m["valor_alvo_centavos"]
        for c in t["cartoes"]:
            compras = sum(x["valor_centavos"] for x in t["transacoes"] if x["cartao_id"] == c["id"])
            pago = sum(p["valor_centavos"] for p in t["pagamentos_fatura"] if p["cartao_id"] == c["id"])
            assert 0 <= c["limite_usado_centavos"] == compras - pago <= c["limite_total_centavos"]
        # o que saiu por cair no futuro foi desfeito no saldo: saldo = inicial + efeito do que ficou
        for conta in t["contas"]:
            assert conta["saldo_centavos"] == conta["saldo_inicial_centavos"] + _efeito(t, conta["id"]), (base, conta["nome"])


@pytest.mark.skipif(shutil.which("node") is None, reason="precisa de Node (roda no CI)")
def test_banco_da_demo_abre_no_sqlite_com_o_esquema_da_api():
    r = _node(ABRIR)
    estado, t = r["estado"], r["tabelas"]
    assert len(estado["transacoes"]) == len(t["transacoes"]) > 400
    assert estado["precisaMigrarLocalStorage"] is False
    for conta in t["contas"]:
        assert conta["saldo_centavos"] == conta["saldo_inicial_centavos"] + _efeito(t, conta["id"])
    for m in estado["metas"]:
        assert m["valorAtual"] == pytest.approx(sum(a["valor"] for a in m["aportes"]))
    # regra da v2 dentro do navegador: meta com dinheiro guardado pede confirmação
    assert "Confirme para apagar" in r["apagarSemConfirmar"]["erro"]
