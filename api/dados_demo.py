"""Dados fictícios para quem entra como visitante (MODO=demo).

São os mesmos da demo do navegador: js/data/demo-dados.js, gerado por
scripts/gerar_demo.py a partir do seed. As datas andam em meses inteiros para o
último mês dos dados ser o mês atual, e o que cairia no futuro sai (com o efeito
desfeito nos saldos), igual a Demo.dadosDeExemplo em js/data/demo.js.

Também tem o "Banco Exemplo": a sincronização do MODO=demo usa esse banco inventado
em vez da Pluggy (as credenciais da Pluggy são do uso pessoal e nunca saem dele).
"""
import calendar
import copy
import json
from datetime import date, datetime, timedelta
from functools import lru_cache

from sqlalchemy import insert

from .config import RAIZ
from .modelos import AporteMeta, Cartao, Categoria, CompraPlanejada, CompraRapida, Configuracao, Conta, Meta, PagamentoFatura, Transacao

ARQUIVO = RAIZ / "js" / "data" / "demo-dados.js"


@lru_cache(maxsize=1)
def seed():
    """O objeto DEMO_SEED do arquivo JS (o gerador escreve JSON puro depois de `const DEMO_SEED =`)."""
    texto = ARQUIVO.read_text(encoding="utf-8")
    inicio = texto.index("const DEMO_SEED = ") + len("const DEMO_SEED = ")
    return json.loads(texto[inicio:texto.rindex("};") + 1])


def deslocar_meses(iso, meses):
    if not iso:
        return iso
    a, m, d = (int(x) for x in iso.split("-"))
    total = a * 12 + (m - 1) + meses
    ano, mes = divmod(total, 12)
    return f"{ano:04d}-{mes + 1:02d}-{min(d, calendar.monthrange(ano, mes + 1)[1]):02d}"


def tabelas_de_exemplo(base: date, dados=None):
    """Cópia das tabelas do seed com as datas trazidas para o mês de `base` (mesma regra do JS)."""
    dados = dados or seed()
    t = {n: copy.deepcopy(linhas) for n, linhas in dados["tabelas"].items()}
    ano_seed, mes_seed = (int(x) for x in dados["hoje"].split("-")[:2])
    meses = (base.year * 12 + base.month - 1) - (ano_seed * 12 + mes_seed - 1)
    hoje = base.isoformat()
    for x in t["transacoes"]:
        x["data"] = deslocar_meses(x["data"], meses)
    for x in t["aportes_meta"]:
        x["data"] = deslocar_meses(x["data"], meses)
    for x in t["pagamentos_fatura"]:
        x["data"] = deslocar_meses(x["data"], meses)
    for x in t["metas"]:
        x["data_limite"] = deslocar_meses(x["data_limite"], meses)
    for x in t["compras_planejadas"]:
        x["data_desejada"] = deslocar_meses(x["data_desejada"], meses)
    contas = {c["id"]: c for c in t["contas"]}
    cartoes = {c["id"]: c for c in t["cartoes"]}
    ficam = []
    for x in t["pagamentos_fatura"]:  # antes das compras: o limite que o pagamento liberou volta primeiro
        if x["data"] <= hoje:
            ficam.append(x)
        else:
            cartoes[x["cartao_id"]]["limite_usado_centavos"] += x["valor_centavos"]
            if x["conta_id"] is not None:
                contas[x["conta_id"]]["saldo_centavos"] += x["valor_centavos"]
    t["pagamentos_fatura"] = ficam
    ficam = []
    for x in t["transacoes"]:
        if x["data"] <= hoje:
            ficam.append(x)
        elif not x["externo_id"]:
            if x["conta_id"] is not None:
                contas[x["conta_id"]]["saldo_centavos"] -= x["valor_centavos"] if x["tipo"] == "income" else -x["valor_centavos"]
            else:
                c = cartoes[x["cartao_id"]]
                c["limite_usado_centavos"] = max(0, c["limite_usado_centavos"] - x["valor_centavos"])
    t["transacoes"] = ficam
    ficam = []
    for x in t["aportes_meta"]:
        if x["data"] <= hoje:
            ficam.append(x)
        elif x["conta_id"] is not None:
            contas[x["conta_id"]]["saldo_centavos"] += x["valor_centavos"]
    t["aportes_meta"] = ficam
    return t


def _data(valor):
    return date.fromisoformat(valor) if valor else None


def _sem(linha, *colunas):
    return {k: v for k, v in linha.items() if k not in colunas}


def categorias_padrao(s, usuario_id):
    """As categorias de sempre, para uma conta nova começar com o orçamento montado."""
    linhas = [{**_sem(c, "usuario_id"), "usuario_id": usuario_id} for c in seed()["tabelas"]["categorias"]]
    s.execute(insert(Categoria), linhas)


def copiar_para(s, usuario_id, base: date):
    """Grava os dados de exemplo para `usuario_id`, com ids novos (os do seed são do usuário 1)."""
    t = tabelas_de_exemplo(base)
    categorias_padrao(s, usuario_id)
    contas, cartoes, metas = {}, {}, {}
    for c in t["contas"]:
        contas[c["id"]] = s.scalar(insert(Conta).values(**_sem(c, "id", "usuario_id"), usuario_id=usuario_id).returning(Conta.id))
    for c in t["cartoes"]:
        cartoes[c["id"]] = s.scalar(insert(Cartao).values(**_sem(c, "id", "usuario_id"), usuario_id=usuario_id).returning(Cartao.id))
    for m in t["metas"]:
        metas[m["id"]] = s.scalar(insert(Meta).values(**_sem(m, "id", "usuario_id", "data_limite"), data_limite=_data(m["data_limite"]),
                                                     usuario_id=usuario_id).returning(Meta.id))
    if t["transacoes"]:
        s.execute(insert(Transacao), [{**_sem(x, "id", "usuario_id"), "usuario_id": usuario_id, "data": _data(x["data"]),
                                       "conta_id": contas.get(x["conta_id"]), "cartao_id": cartoes.get(x["cartao_id"])}
                                      for x in t["transacoes"]])
    if t["aportes_meta"]:
        s.execute(insert(AporteMeta), [{**_sem(a, "id", "usuario_id"), "usuario_id": usuario_id, "data": _data(a["data"]),
                                        "meta_id": metas[a["meta_id"]], "conta_id": contas.get(a["conta_id"])}
                                       for a in t["aportes_meta"]])
    if t["pagamentos_fatura"]:
        s.execute(insert(PagamentoFatura), [{**_sem(p, "id", "usuario_id"), "usuario_id": usuario_id, "data": _data(p["data"]),
                                             "cartao_id": cartoes[p["cartao_id"]], "conta_id": contas.get(p["conta_id"])}
                                            for p in t["pagamentos_fatura"]])
    if t["compras_planejadas"]:
        s.execute(insert(CompraPlanejada), [{**_sem(p, "id", "usuario_id"), "usuario_id": usuario_id, "comprado": bool(p["comprado"]),
                                             "data_desejada": _data(p["data_desejada"])} for p in t["compras_planejadas"]])
    if t["compras_rapidas"]:
        s.execute(insert(CompraRapida), [{**_sem(q, "id", "usuario_id"), "usuario_id": usuario_id, "marcado": bool(q["marcado"])}
                                         for q in t["compras_rapidas"]])
    s.add(Configuracao(usuario_id=usuario_id, chave="migrado_localstorage", valor="demo"))
    s.flush()
    return len(t["transacoes"])


# ------------------------------------------------------------------ Banco Exemplo
_MODELOS = [
    ("Padaria Pão Quente", "11010000", "expense", 18.9, "cartao"), ("Posto Avenida", "19010000", "expense", 150, "conta"),
    ("Mercado Bom Preço", "10000000", "expense", 212.35, "cartao"), ("App de corrida", "19050000", "expense", 27.4, "cartao"),
    ("Farmácia Saúde+", "18000000", "expense", 64.8, "conta"), ("Streaming de vídeo", "09000000", "expense", 39.9, "cartao"),
    ("Pix recebido · Ana", "01000000", "income", 120, "conta"), ("Transferência entre suas contas", "04000000", "expense", 500, "conta"),
    ("Restaurante Sabor Caseiro", "11000000", "expense", 86, "cartao"), ("Livraria Página", "08000000", "expense", 59.9, "cartao"),
]


def banco_exemplo(hoje: date | None = None):
    """O que o "Banco Exemplo" devolveria (mesmo formato de backend.pluggy.coletar): extrato dos
    últimos 15 dias, sempre igual para o mesmo dia. Mesma conta de coletarBancoExemplo (demo.js)."""
    base = hoje or datetime.now().date()
    transacoes = []
    for i in range(14, -1, -1):
        d = base - timedelta(days=i)
        semente = d.day * 7 + (d.month - 1) * 3
        for k in range(2 if semente % 3 == 0 else 1):
            titulo, cat_id, tipo, valor, origem = _MODELOS[(semente + k * 5) % len(_MODELOS)]
            transacoes.append({"externoId": f"exemplo-{d.isoformat()}-{k}", "origem": origem,
                               "externoOrigem": "exemplo-conta" if origem == "conta" else "exemplo-cartao",
                               "titulo": titulo, "data": d.isoformat(), "tipo": tipo,
                               "valor": round(valor * (1 + ((semente + k) % 5) / 20), 2),
                               "categoriaPluggy": None, "categoriaPluggyId": cat_id})
    usado = round(sum(t["valor"] for t in transacoes if t["origem"] == "cartao") + 412.6, 2)
    return {"contas": [{"externoId": "exemplo-conta", "nome": "Banco Exemplo · Conta corrente", "saldo": 2315.4}],
            "cartoes": [{"externoId": "exemplo-cartao", "nome": "Banco Exemplo · Cartão", "limiteTotal": 3000,
                         "limiteUsado": min(usado, 3000), "fechamento": 3, "vencimento": 10}],
            "transacoes": transacoes, "avisos": []}
