"""Grava no SQLite o que o pluggy.py trouxe dos bancos.

Regras:
- Conta e cartão do banco são criados na primeira vez e depois só têm saldo /
  limite usado atualizados. Nome, fechamento e vencimento que você mudar no
  painel são mantidos.
- O saldo das contas sincronizadas é o que o banco informa. Por isso transação
  vinda do banco NÃO mexe no saldo (senão ela seria descontada duas vezes).
- Cada transação do banco entra uma vez só (índice único em externo_id). Se você
  apagar uma, ela vai para transacoes_ignoradas e não volta.
- Transferências entre contas suas, pagamento de fatura e aplicação automática
  ficam de fora: não são gasto nem receita de verdade.
"""
from datetime import date, datetime, timedelta

from . import pluggy
from .banco import gravar_config, ler_config

DIAS_DE_FOLGA = 15  # cada sincronização relê os últimos 15 dias (o banco às vezes lança atrasado)

# ------------------------------------------------- categorias Pluggy -> painel
# A Pluggy manda 'category' (nome em inglês, o mais específico) e 'categoryId'
# (8 dígitos; os 2 primeiros são a categoria principal). Primeiro tenta pelo nome,
# depois pelo prefixo do id. O que não casar vai para "Outros" (dá para mudar depois).
# Os prefixos seguem a ordem da árvore de categorias da Pluggy (01 Income ... 21 Leisure);
# 05 (Transfers) e 19 (Transportation) estão confirmados na documentação.
PULAR = "pular"
POR_NOME = {
    "credit card payment": PULAR,
    "automatic investment": PULAR,
    "salary": "salario",
    "salary/pro-labore": "salario",
    "retirement": "salario",
    "entrepreneurial activities": "freelance",
    "education": "educacao", "online courses": "educacao", "university": "educacao",
    "school": "educacao", "kindergarten": "educacao", "bookstore": "educacao",
    "telecommunications": "moradia", "internet": "moradia", "mobile": "moradia", "tv": "moradia",
    "wellness and fitness": "saude", "gyms and fitness centers": "saude", "sports practice": "saude",
    "wellness": "saude", "health insurance": "saude",
    "tickets": "lazer", "cinema, theater and concerts": "lazer", "stadiums and arenas": "lazer",
    "landmarks and museums": "lazer",
    "gaming": "lazer", "video streaming": "lazer", "music streaming": "lazer",
}
POR_PREFIXO = {
    "01": "outros_r",    # Income (o que não for salário/atividade própria)
    "04": PULAR,         # Same person transfer: dinheiro indo de uma conta sua para outra
    "08": "compras",     # Shopping
    "09": "lazer",       # Digital services
    "10": "alimentacao", # Groceries
    "11": "alimentacao", # Food and drinks
    "12": "lazer",       # Travel
    "14": "lazer",       # Gambling
    "17": "moradia",     # Housing
    "18": "saude",       # Healthcare
    "19": "transporte",  # Transportation
    "21": "lazer",       # Leisure
}
PADRAO = {"income": "outros_r", "expense": "outros"}


def categoria_local(t, existentes):
    """Escolhe a categoria do painel (chave) para uma transação da Pluggy, ou PULAR."""
    nome = (t.get("categoriaPluggy") or "").strip().lower()
    prefixo = str(t.get("categoriaPluggyId") or "")[:2]
    escolha = POR_NOME.get(nome) or POR_PREFIXO.get(prefixo)
    if escolha == PULAR:
        return PULAR
    # a categoria precisa existir e ser do mesmo tipo (receita/despesa) da transação
    if escolha and existentes.get(escolha) == t["tipo"]:
        return escolha
    return PADRAO[t["tipo"]]


# ------------------------------------------------------------------- datas
def data_inicial(con):
    """De quando buscar transações: 90 dias na 1ª vez, depois a última sincronização menos a folga."""
    return data_inicial_de(ler_config(con, "pluggy_ultima_data"))


def data_inicial_de(ultima):
    """O mesmo cálculo a partir da data da última sincronização (ou None). Usado também pela API v2."""
    if ultima:
        return (date.fromisoformat(ultima) - timedelta(days=DIAS_DE_FOLGA)).isoformat()
    try:
        config = pluggy.ler_config() or {}
        dias = int(config.get("diasIniciais") or pluggy.DIAS_INICIAIS_PADRAO)
    except (pluggy.ErroPluggy, ValueError, TypeError):
        dias = pluggy.DIAS_INICIAIS_PADRAO
    return (date.today() - timedelta(days=max(1, min(dias, 365)))).isoformat()


# ------------------------------------------------------------------ gravação
def _id_por_externo(con, tabela, externo_id):
    linha = con.execute(f"SELECT id FROM {tabela} WHERE externo_id = ?", (externo_id,)).fetchone()
    return linha["id"] if linha else None


def gravar(con, coletado):
    """Aplica o resultado de pluggy.coletar() no banco. Tudo numa transação só."""
    contas, cartoes = {}, {}
    for c in coletado["contas"]:
        id_ = _id_por_externo(con, "contas", c["externoId"])
        if id_ is None:
            id_ = con.execute("INSERT INTO contas (nome, saldo, externo_id) VALUES (?, ?, ?)",
                              (c["nome"], c["saldo"], c["externoId"])).lastrowid
        else:
            con.execute("UPDATE contas SET saldo = ? WHERE id = ?", (c["saldo"], id_))
        contas[c["externoId"]] = id_
    for c in coletado["cartoes"]:
        id_ = _id_por_externo(con, "cartoes", c["externoId"])
        if id_ is None:
            id_ = con.execute(
                "INSERT INTO cartoes (nome, limite_total, limite_usado, fechamento, vencimento, externo_id) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (c["nome"], c["limiteTotal"], c["limiteUsado"], c["fechamento"], c["vencimento"], c["externoId"])).lastrowid
        else:
            con.execute("UPDATE cartoes SET limite_total = ?, limite_usado = ? WHERE id = ?",
                        (c["limiteTotal"], c["limiteUsado"], id_))
        cartoes[c["externoId"]] = id_

    existentes = {r["chave"]: r["tipo"] for r in con.execute("SELECT chave, tipo FROM categorias")}
    ignoradas = {r[0] for r in con.execute("SELECT externo_id FROM transacoes_ignoradas")}
    novas = 0
    for t in coletado["transacoes"]:
        if t["externoId"] in ignoradas or not t.get("data"):
            continue
        categoria = categoria_local(t, existentes)
        if categoria == PULAR:
            continue
        conta_id = contas.get(t["externoOrigem"]) if t["origem"] == "conta" else None
        cartao_id = cartoes.get(t["externoOrigem"]) if t["origem"] == "cartao" else None
        if conta_id is None and cartao_id is None:
            continue
        # já existe: pula. (Um INSERT OR IGNORE faria o mesmo, mas gastaria um id a cada
        # sincronização: o AUTOINCREMENT do SQLite não reaproveita o id de um insert ignorado.)
        if _id_por_externo(con, "transacoes", t["externoId"]) is not None:
            continue
        con.execute(
            "INSERT INTO transacoes (titulo, data, categoria, tipo, valor, conta_id, cartao_id, externo_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (t["titulo"], t["data"], categoria, t["tipo"], t["valor"], conta_id, cartao_id, t["externoId"]))
        novas += 1

    agora = datetime.now()
    avisos = "\n".join(coletado.get("avisos") or []) or None
    con.execute("INSERT INTO sincronizacoes (data_hora, novas, avisos) VALUES (?, ?, ?)",
                (agora.strftime("%Y-%m-%d %H:%M:%S"), novas, avisos))
    gravar_config(con, "pluggy_ultima_data", agora.date().isoformat())
    return {"novas": novas, "contas": len(contas), "cartoes": len(cartoes), "avisos": coletado.get("avisos") or []}


def situacao(con):
    """O que a tela mostra: se está configurado e como foi a última sincronização."""
    ultima = con.execute("SELECT data_hora, novas, avisos FROM sincronizacoes ORDER BY id DESC LIMIT 1").fetchone()
    return {
        "configurada": pluggy.configurada(),
        "ultima": None if ultima is None else {
            "quando": ultima["data_hora"], "novas": ultima["novas"],
            "avisos": ultima["avisos"].split("\n") if ultima["avisos"] else [],
        },
    }
