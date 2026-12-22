"""Passa dados do formato antigo para as tabelas da v2.

- copiar_banco_v1(): um banco da v1 (backend/esquema.sql, valores em REAL) para a v2.
  Usado por scripts/migrar_banco_v1.py (o seu banco pessoal, sempre numa cópia) e
  para criar os dados de exemplo de um banco novo.
- importar_localstorage(): o JSON da versão que guardava tudo no navegador.

Regras da conversão:
- reais viram centavos inteiros (arredondando meio centavo para cima);
- saldo inicial da conta = saldo atual - receitas + despesas + aportes e faturas pagas que saíram dela
  (as transações sincronizadas com o banco não entram na conta: elas não mexem no saldo);
- valor guardado da meta = soma dos aportes. Se o valor antigo era maior, a diferença vira
  um aporte "sem conta" (o dinheiro que já estava guardado); se era menor, vale a soma dos
  aportes e isso aparece no relatório.
"""
import sqlite3
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import func, select, text

from . import servicos
from .dinheiro import para_centavos
from .modelos import (
    AporteMeta,
    Cartao,
    Categoria,
    CompraPlanejada,
    CompraRapida,
    Configuracao,
    Conta,
    Meta,
    PagamentoFatura,
    Sincronizacao,
    Transacao,
    TransacaoIgnorada,
)

PASTA_BACKEND = Path(__file__).resolve().parent.parent / "backend"
PRIORIDADES = ("Alta", "Média", "Baixa")


def _data(valor):
    return date.fromisoformat(valor) if valor else None


def _c(valor):
    return None if valor is None else para_centavos(valor)


def ajustar_sequencias(s):
    """No PostgreSQL, ids copiados à mão não avançam a sequência: acerta para o próximo id livre."""
    if s.get_bind().dialect.name != "postgresql":
        return
    for tabela in ("contas", "cartoes", "transacoes", "metas", "aportes_meta", "pagamentos_fatura", "compras_planejadas",
                   "compras_rapidas", "sincronizacoes"):
        s.execute(text(f"SELECT setval(pg_get_serial_sequence('{tabela}', 'id'), "
                       f"COALESCE((SELECT MAX(id) FROM {tabela}), 1), (SELECT MAX(id) FROM {tabela}) IS NOT NULL)"))


# ------------------------------------------------------------ banco da v1
def copiar_banco_v1(con: sqlite3.Connection, s):
    """Copia tudo de uma conexão SQLite da v1 para a sessão da v2 (vazia). Devolve um relatório.
    As linhas ficam com o dono da sessão (o usuário local, no uso pessoal)."""
    con.row_factory = sqlite3.Row
    relatorio = {"contas": 0, "cartoes": 0, "transacoes": 0, "metas": 0, "aportes": 0, "ajustes": []}
    tem = {r["name"] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}

    for r in con.execute("SELECT chave, valor FROM configuracao"):
        if r["chave"] != "versao_esquema":
            s.add(Configuracao(chave=r["chave"], valor=r["valor"]))
    for i, r in enumerate(con.execute("SELECT * FROM categorias ORDER BY rowid")):
        s.add(Categoria(chave=r["chave"], nome=r["nome"], cor=r["cor"], tipo=r["tipo"],
                        limite_mensal_centavos=_c(r["limite_mensal"]) or 0, ordem=i))
    s.flush()

    efeito = {}  # conta_id -> centavos que transações manuais e aportes mudaram no saldo
    for r in con.execute("SELECT * FROM transacoes ORDER BY id"):
        valor = _c(r["valor"])
        if r["conta_id"] is not None and not r["externo_id"]:
            efeito[r["conta_id"]] = efeito.get(r["conta_id"], 0) + (valor if r["tipo"] == "income" else -valor)
    for r in con.execute("SELECT conta_id, valor FROM aportes_meta WHERE conta_id IS NOT NULL"):
        efeito[r["conta_id"]] = efeito.get(r["conta_id"], 0) - _c(r["valor"])
    # um banco da v1 anterior ao pagamento de fatura não tem a tabela
    pagamentos = con.execute("SELECT * FROM pagamentos_fatura ORDER BY id").fetchall() if "pagamentos_fatura" in tem else []
    for p in pagamentos:
        if p["conta_id"] is not None:
            efeito[p["conta_id"]] = efeito.get(p["conta_id"], 0) - _c(p["valor"])

    for r in con.execute("SELECT * FROM contas ORDER BY id"):
        saldo = _c(r["saldo"])
        s.add(Conta(id=r["id"], nome=r["nome"], saldo_centavos=saldo,
                    saldo_inicial_centavos=saldo - efeito.get(r["id"], 0), externo_id=r["externo_id"]))
        relatorio["contas"] += 1
    for r in con.execute("SELECT * FROM cartoes ORDER BY id"):
        s.add(Cartao(id=r["id"], nome=r["nome"], limite_total_centavos=_c(r["limite_total"]),
                     limite_usado_centavos=_c(r["limite_usado"]), fechamento=r["fechamento"], vencimento=r["vencimento"],
                     externo_id=r["externo_id"]))
        relatorio["cartoes"] += 1
    s.flush()
    for p in pagamentos:
        s.add(PagamentoFatura(id=p["id"], cartao_id=p["cartao_id"], conta_id=p["conta_id"], data=_data(p["data"]),
                              valor_centavos=_c(p["valor"])))
    for r in con.execute("SELECT * FROM transacoes ORDER BY id"):
        s.add(Transacao(id=r["id"], titulo=r["titulo"], data=_data(r["data"]), categoria=r["categoria"], tipo=r["tipo"],
                        valor_centavos=_c(r["valor"]), conta_id=r["conta_id"], cartao_id=r["cartao_id"],
                        externo_id=r["externo_id"]))
        relatorio["transacoes"] += 1

    for m in con.execute("SELECT * FROM metas ORDER BY id"):
        s.add(Meta(id=m["id"], titulo=m["titulo"], valor_alvo_centavos=_c(m["valor_alvo"]), categoria=m["categoria"],
                   data_limite=_data(m["data_limite"]), prioridade=m["prioridade"] or "Média"))
        relatorio["metas"] += 1
    s.flush()
    conferir = []
    for m in con.execute("SELECT * FROM metas ORDER BY id"):
        aportes = con.execute("SELECT * FROM aportes_meta WHERE meta_id = ? ORDER BY data, id", (m["id"],)).fetchall()
        for a in aportes:
            s.add(AporteMeta(id=a["id"], meta_id=a["meta_id"], conta_id=a["conta_id"], data=_data(a["data"]),
                             valor_centavos=_c(a["valor"])))
            relatorio["aportes"] += 1
        conferir.append((m["id"], m["titulo"], _c(m["valor_atual"]), sum(_c(a["valor"]) for a in aportes),
                         min((a["data"] for a in aportes), default=None)))
    s.flush()  # os aportes com id antigo entram antes dos ajustes, que ganham ids novos
    ajustar_sequencias(s)
    for args in conferir:
        _conferir_meta(s, *args, relatorio)

    for r in con.execute("SELECT * FROM compras_planejadas ORDER BY id"):
        s.add(CompraPlanejada(id=r["id"], nome=r["nome"], categoria=r["categoria"],
                              valor_estimado_centavos=_c(r["valor_estimado"]), data_desejada=_data(r["data_desejada"]),
                              prioridade=r["prioridade"] or "Média", comprado=bool(r["comprado"])))
    for r in con.execute("SELECT * FROM compras_rapidas ORDER BY id"):
        s.add(CompraRapida(id=r["id"], nome=r["nome"], quantidade=r["quantidade"],
                           valor_real_centavos=_c(r["valor_real"]), marcado=bool(r["marcado"])))
    if "sincronizacoes" in tem:
        for r in con.execute("SELECT * FROM sincronizacoes ORDER BY id"):
            s.add(Sincronizacao(id=r["id"], data_hora=datetime.fromisoformat(r["data_hora"]), novas=r["novas"],
                                avisos=r["avisos"]))
    if "transacoes_ignoradas" in tem:
        for r in con.execute("SELECT externo_id FROM transacoes_ignoradas"):
            s.add(TransacaoIgnorada(externo_id=r["externo_id"]))
    s.flush()
    ajustar_sequencias(s)
    return relatorio


def _conferir_meta(s, meta_id, titulo, antigo, soma, primeira_data, relatorio):
    if antigo > soma:
        s.add(AporteMeta(meta_id=meta_id, conta_id=None, data=_data(primeira_data) or servicos.hoje(),
                         valor_centavos=antigo - soma))
        relatorio["ajustes"].append(f"Meta '{titulo}': {antigo - soma} centavos guardados sem aporte viraram um aporte sem conta.")
    elif antigo < soma:
        relatorio["ajustes"].append(f"Meta '{titulo}': valor guardado antigo menor que a soma dos aportes; vale a soma.")


def dados_iniciais(s):
    """Banco novo da v2: os mesmos dados de exemplo da v1 (backend/dados_iniciais.sql), convertidos."""
    con = sqlite3.connect(":memory:")
    try:
        con.executescript((PASTA_BACKEND / "esquema.sql").read_text(encoding="utf-8"))
        for coluna in ("contas", "cartoes", "transacoes"):
            existentes = {r[1] for r in con.execute(f"PRAGMA table_info({coluna})")}
            if "externo_id" not in existentes:
                con.execute(f"ALTER TABLE {coluna} ADD COLUMN externo_id TEXT")
        con.executescript((PASTA_BACKEND / "dados_iniciais.sql").read_text(encoding="utf-8"))
        copiar_banco_v1(con, s)
    finally:
        con.close()


# -------------------------------------------------------- localStorage antigo
def importar_localstorage(s, dados):
    """Mesma regra da v1 (backend/repositorio.py), com centavos e metas pelos aportes."""
    u = servicos.uid(s)
    for modelo in (PagamentoFatura, AporteMeta, Transacao, Meta, CompraPlanejada, CompraRapida, Conta, Cartao):
        s.query(modelo).filter(modelo.usuario_id == u).delete()
    s.flush()
    proxima_ordem = (s.scalar(select(func.max(Categoria.ordem)).where(Categoria.usuario_id == u)) or 0) + 1

    def garantir_categoria(chave, tipo="expense", nome=None, cor=None, limite=None, atualizar=False):
        nonlocal proxima_ordem
        cat = s.get(Categoria, (u, chave))
        if cat is None:
            s.add(Categoria(chave=chave, nome=nome or chave, cor=cor, tipo=tipo, limite_mensal_centavos=limite or 0,
                            ordem=proxima_ordem))
            proxima_ordem += 1
            s.flush()
        elif atualizar:
            cat.nome, cat.cor, cat.limite_mensal_centavos = nome or chave, cor, limite or 0

    for c in dados.get("categorias") or []:
        garantir_categoria(c["key"], nome=c.get("label"), cor=c.get("color"), limite=_c(c.get("limiteMensal") or 0), atualizar=True)
    contas, cartoes = set(), set()
    for c in dados.get("contas") or []:
        saldo = _c(c.get("saldo") or 0)
        s.add(Conta(id=c["id"], nome=c["nome"], saldo_inicial_centavos=saldo, saldo_centavos=saldo))
        contas.add(c["id"])
    for c in dados.get("cartoes") or []:
        s.add(Cartao(id=c["id"], nome=c["nome"], limite_total_centavos=_c(c.get("limiteTotal") or 0),
                     limite_usado_centavos=_c(c.get("limiteUsado") or 0), fechamento=c.get("fechamento") or 10,
                     vencimento=c.get("vencimento") or 20))
        cartoes.add(c["id"])
    s.flush()
    ignoradas = 0
    for t in dados.get("transacoes") or []:
        conta_id = t["origemId"] if t.get("origemTipo") == "conta" else None
        cartao_id = t["origemId"] if t.get("origemTipo") == "cartao" else None
        if conta_id not in contas and cartao_id not in cartoes:
            ignoradas += 1
            continue
        garantir_categoria(t["categoria"], t.get("tipo", "expense"))
        s.add(Transacao(id=t["id"], titulo=t["titulo"], data=_data(t["data"]), categoria=t["categoria"], tipo=t["tipo"],
                        valor_centavos=_c(t["valor"]), conta_id=conta_id, cartao_id=cartao_id))
    s.flush()
    relatorio = {"ajustes": []}
    for m in dados.get("metas") or []:
        if m.get("categoria"):
            garantir_categoria(m["categoria"])
        s.add(Meta(id=m["id"], titulo=m["titulo"], valor_alvo_centavos=_c(m["valorAlvo"]), categoria=m.get("categoria") or None,
                   data_limite=_data(m.get("dataLimite")),
                   prioridade=m.get("prioridade") if m.get("prioridade") in PRIORIDADES else "Média"))
        s.flush()
        aportes = [a for a in m.get("aportes") or [] if a.get("valor", 0) > 0]
        for a in aportes:
            s.add(AporteMeta(meta_id=m["id"], data=_data(a["data"]), valor_centavos=_c(a["valor"])))
        _conferir_meta(s, m["id"], m["titulo"], _c(m.get("valorAtual") or 0), sum(_c(a["valor"]) for a in aportes),
                       min((a["data"] for a in aportes), default=None), relatorio)
    for p in dados.get("comprasPlanejadas") or []:
        if p.get("categoria"):
            garantir_categoria(p["categoria"])
        s.add(CompraPlanejada(id=p["id"], nome=p["nome"], categoria=p.get("categoria") or None,
                              valor_estimado_centavos=_c(p.get("valorEstimado")), data_desejada=_data(p.get("dataDesejada")),
                              prioridade=p.get("prioridade") if p.get("prioridade") in PRIORIDADES else "Média",
                              comprado=bool(p.get("comprado"))))
    for q in dados.get("comprasRapidas") or []:
        valor = q.get("valorReal")
        s.add(CompraRapida(id=q["id"], nome=q["nome"], quantidade=max(1, int(q.get("quantidade") or 1)),
                           valor_real_centavos=None if valor in (None, "") else _c(float(valor)), marcado=bool(q.get("marcado"))))
    s.flush()
    ajustar_sequencias(s)
    return ignoradas
