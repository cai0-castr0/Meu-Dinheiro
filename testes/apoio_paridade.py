"""Ponte usada por testes/paridade-demo.mjs: recebe pedidos da API, um por linha
(JSON {"metodo", "caminho", "corpo"}), executa no backend Python de verdade e
responde uma linha JSON {"status", "corpo"}.

A primeira resposta, antes de qualquer pedido, são as tabelas do banco recém-criado,
para o modo demonstração (js/data/demo.js) começar exatamente do mesmo ponto.
A rota /api/sincronizar recebe pronto, no corpo, o que a Pluggy "devolveria"."""
import json
import sys

import ambiente

pasta = ambiente.banco_temporario()

from backend import banco, rotas  # noqa: E402

rotas.PREPAROS["/api/sincronizar"] = lambda corpo: corpo


def tabelas():
    con = banco.conectar()
    try:
        saida = {"seq": {r["name"]: r["seq"] for r in con.execute("SELECT name, seq FROM sqlite_sequence")}}
        for nome in ("configuracao", "contas", "cartoes", "categorias", "transacoes", "metas", "aportes_meta",
                     "compras_planejadas", "compras_rapidas", "sincronizacoes", "transacoes_ignoradas"):
            saida[nome] = [dict(r) for r in con.execute(f"SELECT * FROM {nome} ORDER BY rowid")]
        return saida
    finally:
        con.close()


def responder(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


try:
    responder(tabelas())
    for linha in sys.stdin:
        if not linha.strip():
            continue
        pedido = json.loads(linha)
        if pedido.get("tabelas"):
            responder(tabelas())
            continue
        status, corpo = rotas.atender(pedido["metodo"], "/api" + pedido["caminho"], pedido.get("corpo") or {},
                                      registrar=lambda *a: None)
        responder({"status": status, "corpo": corpo})
finally:
    ambiente.limpar(pasta)
