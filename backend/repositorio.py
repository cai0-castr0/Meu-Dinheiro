"""Regras de negócio e consultas SQL do Meu Dinheiro.

Cada função recebe uma conexão aberta (de banco.transacao()) e faz o trabalho
inteiro dentro dela. Assim, por exemplo, lançar uma transação e mexer no saldo
da conta acontecem juntos: se um falhar, nada é gravado.

O banco usa nomes em snake_case (limite_total); o front-end usa camelCase
(limiteTotal). A conversão acontece aqui, nas funções _para_* e nas leituras.
"""
from datetime import date

from .banco import gravar_config, ler_config

PRIORIDADES = ("Alta", "Média", "Baixa")


class ErroDeNegocio(Exception):
    """Erro que deve chegar ao usuário como mensagem (vira resposta HTTP 400/404/409)."""

    def __init__(self, mensagem, status=400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


# ----------------------------------------------------------------- validação
def _texto(dados, campo, obrigatorio=True):
    valor = dados.get(campo)
    valor = "" if valor is None else str(valor).strip()
    if obrigatorio and not valor:
        raise ErroDeNegocio(f"O campo '{campo}' é obrigatório.")
    return valor or None


def _numero(dados, campo, obrigatorio=True, minimo=None):
    valor = dados.get(campo)
    if valor in (None, ""):
        if obrigatorio:
            raise ErroDeNegocio(f"O campo '{campo}' é obrigatório.")
        return None
    try:
        numero = round(float(str(valor).replace(",", ".")), 2)
    except ValueError:
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser um número.")
    if minimo is not None and numero < minimo:
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser no mínimo {minimo}.")
    return numero


def _inteiro(dados, campo, padrao=None):
    valor = dados.get(campo)
    if valor in (None, ""):
        return padrao
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser um número inteiro.")


def _prioridade(dados):
    p = dados.get("prioridade") or "Média"
    if p not in PRIORIDADES:
        raise ErroDeNegocio("Prioridade inválida.")
    return p


def _existe(con, tabela, id_):
    if con.execute(f"SELECT 1 FROM {tabela} WHERE id = ?", (id_,)).fetchone() is None:
        raise ErroDeNegocio("Registro não encontrado.", 404)


def _hoje():
    return date.today().isoformat()


# ------------------------------------------------------------------- leitura
def estado(con):
    """Tudo o que o painel precisa, no formato que o front-end já usa."""
    contas = [dict(r) for r in con.execute("SELECT id, nome, saldo FROM contas ORDER BY id")]
    cartoes = [dict(r) for r in con.execute(
        "SELECT id, nome, limite_total AS limiteTotal, limite_usado AS limiteUsado, fechamento, vencimento "
        "FROM cartoes ORDER BY id")]
    categorias = [dict(r) for r in con.execute(
        "SELECT chave AS key, nome AS label, cor AS color, limite_mensal AS limiteMensal "
        "FROM categorias WHERE tipo = 'expense' ORDER BY rowid")]
    transacoes = [dict(r) for r in con.execute(
        "SELECT id, titulo, data, categoria, tipo, valor, "
        "CASE WHEN conta_id IS NOT NULL THEN 'conta' ELSE 'cartao' END AS origemTipo, "
        "COALESCE(conta_id, cartao_id) AS origemId FROM transacoes ORDER BY data, id")]
    metas = [dict(r) for r in con.execute(
        "SELECT id, titulo, valor_alvo AS valorAlvo, valor_atual AS valorAtual, categoria, "
        "data_limite AS dataLimite, prioridade FROM metas ORDER BY id")]
    aportes = {}
    for r in con.execute("SELECT meta_id, data, valor FROM aportes_meta ORDER BY data, id"):
        aportes.setdefault(r["meta_id"], []).append({"data": r["data"], "valor": r["valor"]})
    for m in metas:
        m["aportes"] = aportes.get(m["id"], [])
    planejadas = [dict(r) for r in con.execute(
        "SELECT id, nome, categoria, valor_estimado AS valorEstimado, data_desejada AS dataDesejada, "
        "prioridade, comprado FROM compras_planejadas ORDER BY id")]
    for p in planejadas:
        p["comprado"] = bool(p["comprado"])
    rapidas = [dict(r) for r in con.execute(
        "SELECT id, nome, quantidade, valor_real AS valorReal, marcado FROM compras_rapidas ORDER BY id")]
    for q in rapidas:
        q["marcado"] = bool(q["marcado"])
    return {
        "contas": contas, "cartoes": cartoes, "categorias": categorias, "transacoes": transacoes,
        "metas": metas, "comprasPlanejadas": planejadas, "comprasRapidas": rapidas,
        "precisaMigrarLocalStorage": ler_config(con, "migrado_localstorage") is None,
    }


# -------------------------------------------------------------------- contas
def salvar_conta(con, dados, id_=None):
    valores = (_texto(dados, "nome"), _numero(dados, "saldo"))
    if id_ is None:
        return con.execute("INSERT INTO contas (nome, saldo) VALUES (?, ?)", valores).lastrowid
    _existe(con, "contas", id_)
    con.execute("UPDATE contas SET nome = ?, saldo = ? WHERE id = ?", (*valores, id_))
    return id_


def apagar_conta(con, id_):
    _existe(con, "contas", id_)
    if con.execute("SELECT 1 FROM transacoes WHERE conta_id = ? LIMIT 1", (id_,)).fetchone():
        raise ErroDeNegocio("Essa conta tem transações. Apague ou mude as transações antes.", 409)
    con.execute("DELETE FROM contas WHERE id = ?", (id_,))


# ------------------------------------------------------------------- cartões
def salvar_cartao(con, dados, id_=None):
    fechamento = _inteiro(dados, "fechamento", 10)
    vencimento = _inteiro(dados, "vencimento", 20)
    if not (1 <= fechamento <= 31 and 1 <= vencimento <= 31):
        raise ErroDeNegocio("Os dias de fechamento e vencimento precisam estar entre 1 e 31.")
    valores = (
        _texto(dados, "nome"),
        _numero(dados, "limiteTotal", minimo=0),
        _numero(dados, "limiteUsado", obrigatorio=False) or 0,
        fechamento,
        vencimento,
    )
    if id_ is None:
        return con.execute(
            "INSERT INTO cartoes (nome, limite_total, limite_usado, fechamento, vencimento) VALUES (?, ?, ?, ?, ?)",
            valores).lastrowid
    _existe(con, "cartoes", id_)
    con.execute(
        "UPDATE cartoes SET nome = ?, limite_total = ?, limite_usado = ?, fechamento = ?, vencimento = ? WHERE id = ?",
        (*valores, id_))
    return id_


def apagar_cartao(con, id_):
    _existe(con, "cartoes", id_)
    if con.execute("SELECT 1 FROM transacoes WHERE cartao_id = ? LIMIT 1", (id_,)).fetchone():
        raise ErroDeNegocio("Esse cartão tem transações. Apague ou mude as transações antes.", 409)
    con.execute("DELETE FROM cartoes WHERE id = ?", (id_,))


# ---------------------------------------------------------------- categorias
def atualizar_limite_categoria(con, chave, dados):
    limite = _numero(dados, "limiteMensal", minimo=0)
    cur = con.execute("UPDATE categorias SET limite_mensal = ? WHERE chave = ? AND tipo = 'expense'", (limite, chave))
    if cur.rowcount == 0:
        raise ErroDeNegocio("Categoria não encontrada.", 404)


# ---------------------------------------------------------------- transações
def _ler_transacao(dados):
    tipo = dados.get("tipo")
    if tipo not in ("income", "expense"):
        raise ErroDeNegocio("Tipo de transação inválido.")
    origem_tipo = dados.get("origemTipo")
    origem_id = _inteiro(dados, "origemId")
    if origem_tipo not in ("conta", "cartao") or origem_id is None:
        raise ErroDeNegocio("Escolha a conta ou o cartão da transação.")
    data_tx = _texto(dados, "data")
    try:
        date.fromisoformat(data_tx)
    except ValueError:
        raise ErroDeNegocio("Data inválida.")
    return {
        "titulo": _texto(dados, "titulo"),
        "data": data_tx,
        "categoria": _texto(dados, "categoria"),
        "tipo": tipo,
        "valor": _numero(dados, "valor", minimo=0.01),
        "conta_id": origem_id if origem_tipo == "conta" else None,
        "cartao_id": origem_id if origem_tipo == "cartao" else None,
    }


def _aplicar_no_saldo(con, tx, fator):
    """fator = +1 ao lançar a transação, -1 ao desfazer (editar ou apagar)."""
    if tx["conta_id"] is not None:
        delta = tx["valor"] if tx["tipo"] == "income" else -tx["valor"]
        cur = con.execute("UPDATE contas SET saldo = round(saldo + ?, 2) WHERE id = ?", (delta * fator, tx["conta_id"]))
    else:
        cur = con.execute("UPDATE cartoes SET limite_usado = round(limite_usado + ?, 2) WHERE id = ?",
                          (tx["valor"] * fator, tx["cartao_id"]))
    if cur.rowcount == 0:
        raise ErroDeNegocio("A conta ou o cartão escolhido não existe.")


def _verificar_categoria(con, chave):
    if con.execute("SELECT 1 FROM categorias WHERE chave = ?", (chave,)).fetchone() is None:
        raise ErroDeNegocio("Categoria não encontrada.")


def criar_transacao(con, dados):
    tx = _ler_transacao(dados)
    _verificar_categoria(con, tx["categoria"])
    _aplicar_no_saldo(con, tx, +1)
    return con.execute(
        "INSERT INTO transacoes (titulo, data, categoria, tipo, valor, conta_id, cartao_id) "
        "VALUES (:titulo, :data, :categoria, :tipo, :valor, :conta_id, :cartao_id)", tx).lastrowid


def atualizar_transacao(con, id_, dados):
    antiga = con.execute("SELECT * FROM transacoes WHERE id = ?", (id_,)).fetchone()
    if antiga is None:
        raise ErroDeNegocio("Transação não encontrada.", 404)
    nova = _ler_transacao(dados)
    _verificar_categoria(con, nova["categoria"])
    _aplicar_no_saldo(con, dict(antiga), -1)
    _aplicar_no_saldo(con, nova, +1)
    con.execute(
        "UPDATE transacoes SET titulo = :titulo, data = :data, categoria = :categoria, tipo = :tipo, "
        "valor = :valor, conta_id = :conta_id, cartao_id = :cartao_id WHERE id = :id", {**nova, "id": id_})
    return id_


def apagar_transacao(con, id_):
    antiga = con.execute("SELECT * FROM transacoes WHERE id = ?", (id_,)).fetchone()
    if antiga is None:
        raise ErroDeNegocio("Transação não encontrada.", 404)
    _aplicar_no_saldo(con, dict(antiga), -1)
    con.execute("DELETE FROM transacoes WHERE id = ?", (id_,))


# --------------------------------------------------------------------- metas
def salvar_meta(con, dados, id_=None):
    valores = (
        _texto(dados, "titulo"),
        _numero(dados, "valorAlvo", minimo=0.01),
        _numero(dados, "valorAtual", obrigatorio=False, minimo=0) or 0,
        _texto(dados, "categoria", obrigatorio=False),
        _texto(dados, "dataLimite", obrigatorio=False),
        _prioridade(dados),
    )
    if id_ is None:
        return con.execute(
            "INSERT INTO metas (titulo, valor_alvo, valor_atual, categoria, data_limite, prioridade) VALUES (?, ?, ?, ?, ?, ?)",
            valores).lastrowid
    _existe(con, "metas", id_)
    con.execute(
        "UPDATE metas SET titulo = ?, valor_alvo = ?, valor_atual = ?, categoria = ?, data_limite = ?, prioridade = ? WHERE id = ?",
        (*valores, id_))
    return id_


def apagar_meta(con, id_):
    _existe(con, "metas", id_)
    con.execute("DELETE FROM metas WHERE id = ?", (id_,))  # os aportes saem junto (ON DELETE CASCADE)


def aportar_meta(con, meta_id, dados):
    """Tira o dinheiro da conta e soma na meta, sem passar do valor alvo."""
    meta = con.execute("SELECT valor_alvo, valor_atual FROM metas WHERE id = ?", (meta_id,)).fetchone()
    if meta is None:
        raise ErroDeNegocio("Meta não encontrada.", 404)
    valor = _numero(dados, "valor", minimo=0.01)
    conta_id = _inteiro(dados, "contaId")
    _existe(con, "contas", conta_id)
    aplicado = round(min(valor, max(0, meta["valor_alvo"] - meta["valor_atual"])), 2)
    if aplicado <= 0:
        raise ErroDeNegocio("Essa meta já foi atingida.")
    con.execute("UPDATE contas SET saldo = round(saldo - ?, 2) WHERE id = ?", (aplicado, conta_id))
    con.execute("UPDATE metas SET valor_atual = round(valor_atual + ?, 2) WHERE id = ?", (aplicado, meta_id))
    con.execute("INSERT INTO aportes_meta (meta_id, conta_id, data, valor) VALUES (?, ?, ?, ?)",
                (meta_id, conta_id, _hoje(), aplicado))
    return aplicado


# -------------------------------------------------------- compras planejadas
def salvar_planejada(con, dados, id_=None):
    valores = (
        _texto(dados, "nome"),
        _texto(dados, "categoria", obrigatorio=False),
        _numero(dados, "valorEstimado", obrigatorio=False, minimo=0),
        _texto(dados, "dataDesejada", obrigatorio=False),
        _prioridade(dados),
        1 if dados.get("comprado") else 0,
    )
    if id_ is None:
        return con.execute(
            "INSERT INTO compras_planejadas (nome, categoria, valor_estimado, data_desejada, prioridade, comprado) "
            "VALUES (?, ?, ?, ?, ?, ?)", valores).lastrowid
    _existe(con, "compras_planejadas", id_)
    con.execute(
        "UPDATE compras_planejadas SET nome = ?, categoria = ?, valor_estimado = ?, data_desejada = ?, "
        "prioridade = ?, comprado = ? WHERE id = ?", (*valores, id_))
    return id_


def alternar_planejada(con, id_):
    _existe(con, "compras_planejadas", id_)
    con.execute("UPDATE compras_planejadas SET comprado = 1 - comprado WHERE id = ?", (id_,))


def apagar_planejada(con, id_):
    _existe(con, "compras_planejadas", id_)
    con.execute("DELETE FROM compras_planejadas WHERE id = ?", (id_,))


# ------------------------------------------------------- lista rápida (mercado)
def criar_rapida(con, dados):
    quantidade = _inteiro(dados, "quantidade", 1)
    if quantidade < 1:
        raise ErroDeNegocio("A quantidade precisa ser pelo menos 1.")
    return con.execute("INSERT INTO compras_rapidas (nome, quantidade) VALUES (?, ?)",
                       (_texto(dados, "nome"), quantidade)).lastrowid


def atualizar_rapida(con, id_, dados):
    """Muda só o que vier no corpo: valorReal e/ou marcado."""
    _existe(con, "compras_rapidas", id_)
    if "valorReal" in dados:
        con.execute("UPDATE compras_rapidas SET valor_real = ? WHERE id = ?",
                    (_numero(dados, "valorReal", obrigatorio=False, minimo=0), id_))
    if "marcado" in dados:
        con.execute("UPDATE compras_rapidas SET marcado = ? WHERE id = ?", (1 if dados["marcado"] else 0, id_))


def apagar_rapida(con, id_):
    _existe(con, "compras_rapidas", id_)
    con.execute("DELETE FROM compras_rapidas WHERE id = ?", (id_,))


def finalizar_rapidas(con, dados):
    """Soma os itens marcados, lança uma despesa no extrato e tira esses itens da lista."""
    total = con.execute("SELECT COALESCE(SUM(valor_real), 0) FROM compras_rapidas WHERE marcado = 1").fetchone()[0]
    total = round(total, 2)
    if total <= 0:
        raise ErroDeNegocio("Nenhum valor informado.")
    criar_transacao(con, {
        "titulo": dados.get("titulo") or "Compras do mercado",
        "data": _hoje(),
        "categoria": dados.get("categoria"),
        "tipo": "expense",
        "valor": total,
        "origemTipo": dados.get("origemTipo"),
        "origemId": dados.get("origemId"),
    })
    con.execute("DELETE FROM compras_rapidas WHERE marcado = 1")
    return total


# ---------------------------------------- migração única do localStorage antigo
def migrar_localstorage(con, dados):
    """Troca os dados de exemplo pelos que estavam salvos no navegador (versão antiga).

    Só roda uma vez: depois disso a chave 'migrado_localstorage' fica gravada e
    novas chamadas são recusadas. Não é uma importação aberta ao usuário.
    """
    if ler_config(con, "migrado_localstorage") is not None:
        raise ErroDeNegocio("Os dados do navegador já foram migrados.", 409)

    for tabela in ("aportes_meta", "transacoes", "metas", "compras_planejadas", "compras_rapidas", "contas", "cartoes"):
        con.execute(f"DELETE FROM {tabela}")

    for c in dados.get("categorias") or []:
        con.execute(
            "INSERT INTO categorias (chave, nome, cor, tipo, limite_mensal) VALUES (?, ?, ?, 'expense', ?) "
            "ON CONFLICT(chave) DO UPDATE SET nome = excluded.nome, cor = excluded.cor, limite_mensal = excluded.limite_mensal",
            (c["key"], c.get("label") or c["key"], c.get("color"), c.get("limiteMensal") or 0))
    for c in dados.get("contas") or []:
        con.execute("INSERT INTO contas (id, nome, saldo) VALUES (?, ?, ?)", (c["id"], c["nome"], c.get("saldo") or 0))
    for c in dados.get("cartoes") or []:
        con.execute(
            "INSERT INTO cartoes (id, nome, limite_total, limite_usado, fechamento, vencimento) VALUES (?, ?, ?, ?, ?, ?)",
            (c["id"], c["nome"], c.get("limiteTotal") or 0, c.get("limiteUsado") or 0,
             c.get("fechamento") or 10, c.get("vencimento") or 20))

    contas = {r[0] for r in con.execute("SELECT id FROM contas")}
    cartoes = {r[0] for r in con.execute("SELECT id FROM cartoes")}
    ignoradas = 0
    for t in dados.get("transacoes") or []:
        conta_id = t["origemId"] if t.get("origemTipo") == "conta" else None
        cartao_id = t["origemId"] if t.get("origemTipo") == "cartao" else None
        if (conta_id not in contas) and (cartao_id not in cartoes):
            ignoradas += 1  # transação de uma conta/cartão que já tinha sido apagado
            continue
        con.execute("INSERT OR IGNORE INTO categorias (chave, nome, tipo) VALUES (?, ?, ?)",
                    (t["categoria"], t["categoria"], t.get("tipo", "expense")))
        con.execute(
            "INSERT INTO transacoes (id, titulo, data, categoria, tipo, valor, conta_id, cartao_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (t["id"], t["titulo"], t["data"], t["categoria"], t["tipo"], t["valor"], conta_id, cartao_id))

    for m in dados.get("metas") or []:
        if m.get("categoria"):
            con.execute("INSERT OR IGNORE INTO categorias (chave, nome, tipo) VALUES (?, ?, 'expense')",
                        (m["categoria"], m["categoria"]))
        con.execute(
            "INSERT INTO metas (id, titulo, valor_alvo, valor_atual, categoria, data_limite, prioridade) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (m["id"], m["titulo"], m["valorAlvo"], m.get("valorAtual") or 0, m.get("categoria") or None,
             m.get("dataLimite") or None, m.get("prioridade") if m.get("prioridade") in PRIORIDADES else "Média"))
        for a in m.get("aportes") or []:
            if a.get("valor", 0) > 0:
                con.execute("INSERT INTO aportes_meta (meta_id, data, valor) VALUES (?, ?, ?)", (m["id"], a["data"], a["valor"]))

    for p in dados.get("comprasPlanejadas") or []:
        if p.get("categoria"):
            con.execute("INSERT OR IGNORE INTO categorias (chave, nome, tipo) VALUES (?, ?, 'expense')",
                        (p["categoria"], p["categoria"]))
        con.execute(
            "INSERT INTO compras_planejadas (id, nome, categoria, valor_estimado, data_desejada, prioridade, comprado) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (p["id"], p["nome"], p.get("categoria") or None, p.get("valorEstimado"), p.get("dataDesejada") or None,
             p.get("prioridade") if p.get("prioridade") in PRIORIDADES else "Média", 1 if p.get("comprado") else 0))
    for q in dados.get("comprasRapidas") or []:
        valor = q.get("valorReal")
        con.execute(
            "INSERT INTO compras_rapidas (id, nome, quantidade, valor_real, marcado) VALUES (?, ?, ?, ?, ?)",
            (q["id"], q["nome"], max(1, int(q.get("quantidade") or 1)),
             None if valor in (None, "") else float(valor), 1 if q.get("marcado") else 0))

    gravar_config(con, "migrado_localstorage", _hoje())
    return ignoradas


def marcar_sem_migracao(con):
    """Chamado quando o navegador não tinha dados antigos: não há o que migrar."""
    if ler_config(con, "migrado_localstorage") is None:
        gravar_config(con, "migrado_localstorage", "nada")
