"""Regras de negócio e consultas SQL do Meu Dinheiro.

Cada função recebe uma conexão aberta (de banco.transacao()) e faz o trabalho
inteiro dentro dela. Assim, por exemplo, lançar uma transação e mexer no saldo
da conta acontecem juntos: se um falhar, nada é gravado.

O banco usa nomes em snake_case (limite_total); o front-end usa camelCase
(limiteTotal). A conversão acontece aqui, nas funções _para_* e nas leituras.
"""
import math
import re
from datetime import date

from . import sincronizacao
from .banco import gravar_config, ler_config

PRIORIDADES = ("Alta", "Média", "Baixa")


class ErroDeNegocio(Exception):
    """Erro que deve chegar ao usuário como mensagem (vira resposta HTTP 400/404/409)."""

    def __init__(self, mensagem, status=400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


# ----------------------------------------------------------------- validação
VALOR_MAXIMO = 1_000_000_000  # R$ 1 bilhão: acima disso é erro de digitação
TAMANHO_TEXTO = 120           # caracteres de um nome ou título
ANO_MINIMO, ANO_MAXIMO = 1900, 2100
_FORMATO_DATA = re.compile(r"\d{4}-\d{2}-\d{2}")


def _texto(dados, campo, obrigatorio=True, maximo=TAMANHO_TEXTO):
    valor = dados.get(campo)
    if valor is not None and (isinstance(valor, bool) or not isinstance(valor, (str, int, float))):
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser um texto.")
    valor = "" if valor is None else str(valor).strip()
    if obrigatorio and not valor:
        raise ErroDeNegocio(f"O campo '{campo}' é obrigatório.")
    if len(valor) > maximo:
        raise ErroDeNegocio(f"O campo '{campo}' pode ter no máximo {maximo} caracteres.")
    return valor or None


def _numero(dados, campo, obrigatorio=True, minimo=None, maximo=VALOR_MAXIMO):
    valor = dados.get(campo)
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        if obrigatorio:
            raise ErroDeNegocio(f"O campo '{campo}' é obrigatório.")
        return None
    if isinstance(valor, bool) or not isinstance(valor, (str, int, float)):
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser um número.")
    try:
        numero = float(str(valor).strip().replace(",", "."))
    except ValueError:
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser um número.")
    if not math.isfinite(numero):  # nan, inf, 1e309...
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser um número.")
    numero = round(numero, 2)
    if minimo is not None and numero < minimo:
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser no mínimo {_brl(minimo)}.")
    if abs(numero) > maximo:
        raise ErroDeNegocio(f"O campo '{campo}' passa do máximo permitido ({_brl(maximo)}).")
    return numero


def _inteiro(dados, campo, padrao=None):
    valor = dados.get(campo)
    if valor is None or valor == "":
        return padrao
    if isinstance(valor, bool):
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser um número inteiro.")
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    if isinstance(valor, str) and re.fullmatch(r"-?\d{1,15}", valor.strip()):
        valor = int(valor)
    if not isinstance(valor, int) or abs(valor) >= 10 ** 15:
        raise ErroDeNegocio(f"O campo '{campo}' precisa ser um número inteiro.")
    return valor


def _data(dados, campo, obrigatorio=True):
    """Data no formato AAAA-MM-DD, entre 1900 e 2100."""
    valor = _texto(dados, campo, obrigatorio=obrigatorio)
    if valor is None:
        return None
    try:
        if not _FORMATO_DATA.fullmatch(valor):
            raise ValueError
        d = date.fromisoformat(valor)
    except ValueError:
        raise ErroDeNegocio(f"Data inválida em '{campo}' (use AAAA-MM-DD).")
    if not ANO_MINIMO <= d.year <= ANO_MAXIMO:
        raise ErroDeNegocio(f"A data em '{campo}' precisa estar entre {ANO_MINIMO} e {ANO_MAXIMO}.")
    return valor


def _prioridade(dados):
    p = dados.get("prioridade") or "Média"
    if p not in PRIORIDADES:
        raise ErroDeNegocio("Prioridade inválida.")
    return p


def _existe(con, tabela, id_):
    if con.execute(f"SELECT 1 FROM {tabela} WHERE id = ?", (id_,)).fetchone() is None:
        raise ErroDeNegocio("Registro não encontrado.", 404)


def _categoria(con, chave, tipo=None):
    """Confere se a categoria existe (e, se tipo for dado, se é de receita/despesa)."""
    if chave is None:
        return None
    linha = con.execute("SELECT tipo FROM categorias WHERE chave = ?", (chave,)).fetchone()
    if linha is None:
        raise ErroDeNegocio("Categoria não encontrada.")
    if tipo is not None and linha["tipo"] != tipo:
        raise ErroDeNegocio("Essa categoria é de receita, não de despesa." if tipo == "expense"
                            else "Essa categoria é de despesa, não de receita.")
    return chave


def _brl(valor):
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _hoje():
    return date.today().isoformat()


# ------------------------------------------------------------------- leitura
def estado(con):
    """Tudo o que o painel precisa, no formato que o front-end já usa."""
    contas = [dict(r) for r in con.execute(
        "SELECT id, nome, saldo, externo_id IS NOT NULL AS sincronizada FROM contas ORDER BY id")]
    cartoes = [dict(r) for r in con.execute(
        "SELECT id, nome, limite_total AS limiteTotal, limite_usado AS limiteUsado, fechamento, vencimento, "
        "externo_id IS NOT NULL AS sincronizada FROM cartoes ORDER BY id")]
    pagamentos = {}
    for r in con.execute("SELECT id, cartao_id, conta_id, data, valor FROM pagamentos_fatura ORDER BY data, id"):
        pagamentos.setdefault(r["cartao_id"], []).append(
            {"id": r["id"], "data": r["data"], "valor": r["valor"], "contaId": r["conta_id"]})
    for c in cartoes:
        c["pagamentos"] = pagamentos.get(c["id"], [])
    categorias = [dict(r) for r in con.execute(
        "SELECT chave AS key, nome AS label, cor AS color, limite_mensal AS limiteMensal "
        "FROM categorias WHERE tipo = 'expense' ORDER BY rowid")]
    transacoes = [dict(r) for r in con.execute(
        "SELECT id, titulo, data, categoria, tipo, valor, "
        "CASE WHEN conta_id IS NOT NULL THEN 'conta' ELSE 'cartao' END AS origemTipo, "
        "COALESCE(conta_id, cartao_id) AS origemId, externo_id IS NOT NULL AS sincronizada "
        "FROM transacoes ORDER BY data, id")]
    for item in contas + cartoes + transacoes:
        item["sincronizada"] = bool(item["sincronizada"])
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
        "sincronizacao": sincronizacao.situacao(con),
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
    limite_total = _numero(dados, "limiteTotal", minimo=0.01)
    limite_usado = _numero(dados, "limiteUsado", obrigatorio=False, minimo=0) or 0
    if limite_usado > limite_total:
        raise ErroDeNegocio("O limite utilizado não pode ser maior que o limite total.")
    valores = (_texto(dados, "nome"), limite_total, limite_usado, fechamento, vencimento)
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
    con.execute("DELETE FROM cartoes WHERE id = ?", (id_,))  # os pagamentos saem junto (ON DELETE CASCADE)


def pagar_fatura(con, cartao_id, dados):
    """Tira o dinheiro da conta e libera o limite do cartão. Pode ser parcial, nunca maior que o utilizado.
    Como numa despesa comum, a conta pode ficar negativa (o pagamento já aconteceu no banco)."""
    valor = _numero(dados, "valor", minimo=0.01)
    conta_id = _inteiro(dados, "contaId")
    data = _data(dados, "data", obrigatorio=False) or _hoje()
    cartao = con.execute("SELECT limite_usado, externo_id FROM cartoes WHERE id = ?", (cartao_id,)).fetchone()
    if cartao is None:
        raise ErroDeNegocio("Cartão não encontrado.", 404)
    if cartao["externo_id"]:
        raise ErroDeNegocio("Esse cartão vem do banco: o pagamento aparece sozinho na próxima sincronização.")
    if conta_id is None:
        raise ErroDeNegocio("Escolha a conta de onde sai o pagamento.")
    _existe(con, "contas", conta_id)
    if cartao["limite_usado"] <= 0:
        raise ErroDeNegocio("Esse cartão não tem fatura em aberto.")
    if valor > cartao["limite_usado"] + 0.001:
        raise ErroDeNegocio(f"O pagamento não pode ser maior que o valor utilizado do cartão ({_brl(cartao['limite_usado'])}).")
    con.execute("UPDATE contas SET saldo = round(saldo - ?, 2) WHERE id = ?", (valor, conta_id))
    con.execute("UPDATE cartoes SET limite_usado = round(limite_usado - ?, 2) WHERE id = ?", (valor, cartao_id))
    return con.execute("INSERT INTO pagamentos_fatura (cartao_id, conta_id, data, valor) VALUES (?, ?, ?, ?)",
                       (cartao_id, conta_id, data, valor)).lastrowid


def desfazer_pagamento(con, cartao_id, id_):
    """Apaga um pagamento lançado errado: o dinheiro volta para a conta e o limite volta a ficar usado."""
    pagamento = con.execute("SELECT conta_id, valor FROM pagamentos_fatura WHERE id = ? AND cartao_id = ?",
                            (id_, cartao_id)).fetchone()
    if pagamento is None:
        raise ErroDeNegocio("Pagamento não encontrado.", 404)
    cartao = con.execute("SELECT limite_total, limite_usado FROM cartoes WHERE id = ?", (cartao_id,)).fetchone()
    usado = round(max(0, cartao["limite_usado"]) + pagamento["valor"], 2)
    if usado > cartao["limite_total"] + 0.001:
        raise ErroDeNegocio("Desfazer esse pagamento faria o cartão passar do limite. Apague antes as compras feitas depois dele.", 409)
    con.execute("UPDATE cartoes SET limite_usado = ? WHERE id = ?", (usado, cartao_id))
    if pagamento["conta_id"] is not None:
        con.execute("UPDATE contas SET saldo = round(saldo + ?, 2) WHERE id = ?", (pagamento["valor"], pagamento["conta_id"]))
    con.execute("DELETE FROM pagamentos_fatura WHERE id = ?", (id_,))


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
    if tipo == "income" and origem_tipo == "cartao":
        raise ErroDeNegocio("Receitas entram numa conta, não no cartão de crédito.")
    return {
        "titulo": _texto(dados, "titulo"),
        "data": _data(dados, "data"),
        "categoria": _texto(dados, "categoria"),
        "tipo": tipo,
        "valor": _numero(dados, "valor", minimo=0.01),
        "conta_id": origem_id if origem_tipo == "conta" else None,
        "cartao_id": origem_id if origem_tipo == "cartao" else None,
    }


def _aplicar_no_saldo(con, tx, fator):
    """fator = +1 ao lançar a transação, -1 ao desfazer (editar ou apagar).

    Transação vinda do banco (externo_id) não mexe em nada: o saldo e o limite
    usado dessas contas/cartões já vêm prontos do banco na sincronização."""
    if tx.get("externo_id"):
        return
    if tx["cartao_id"] is not None:
        return _mudar_limite_usado(con, tx["cartao_id"], tx["valor"] * fator, tx["valor"])
    delta = tx["valor"] if tx["tipo"] == "income" else -tx["valor"]
    cur = con.execute("UPDATE contas SET saldo = round(saldo + ?, 2) WHERE id = ?", (delta * fator, tx["conta_id"]))
    if cur.rowcount == 0:
        raise ErroDeNegocio("A conta ou o cartão escolhido não existe.")


def _mudar_limite_usado(con, cartao_id, delta, valor):
    """Soma delta ao limite usado, que nunca fica abaixo de zero: apagar ou diminuir uma compra
    de fatura já paga não libera limite de novo. valor é o da compra, para a mensagem de erro."""
    cartao = con.execute("SELECT limite_total, limite_usado FROM cartoes WHERE id = ?", (cartao_id,)).fetchone()
    if cartao is None:
        raise ErroDeNegocio("A conta ou o cartão escolhido não existe.")
    usado = round(max(0, max(0, cartao["limite_usado"]) + delta), 2)
    if delta > 0 and usado > cartao["limite_total"] + 0.001:
        disponivel = cartao["limite_total"] - (usado - valor)
        raise ErroDeNegocio(f"Limite insuficiente no cartão: disponível {_brl(max(0, disponivel))}.")
    con.execute("UPDATE cartoes SET limite_usado = ? WHERE id = ?", (usado, cartao_id))


def criar_transacao(con, dados):
    tx = _ler_transacao(dados)
    _categoria(con, tx["categoria"], tx["tipo"])
    _aplicar_no_saldo(con, tx, +1)
    return con.execute(
        "INSERT INTO transacoes (titulo, data, categoria, tipo, valor, conta_id, cartao_id) "
        "VALUES (:titulo, :data, :categoria, :tipo, :valor, :conta_id, :cartao_id)", tx).lastrowid


def atualizar_transacao(con, id_, dados):
    antiga = con.execute("SELECT * FROM transacoes WHERE id = ?", (id_,)).fetchone()
    if antiga is None:
        raise ErroDeNegocio("Transação não encontrada.", 404)
    antiga = dict(antiga)
    nova = _ler_transacao(dados)
    _categoria(con, nova["categoria"], nova["tipo"])
    if antiga["externo_id"]:
        # Veio do banco: valor, data, tipo e conta são o que o banco diz. Só título e categoria mudam.
        if any(nova[c] != antiga[c] for c in ("data", "tipo", "conta_id", "cartao_id")) or abs(nova["valor"] - antiga["valor"]) > 0.001:
            raise ErroDeNegocio("Transação que veio do banco só pode mudar título e categoria.")
        nova["externo_id"] = antiga["externo_id"]
    if not antiga["externo_id"] and nova["cartao_id"] is not None and nova["cartao_id"] == antiga["cartao_id"]:
        # mesmo cartão: só a diferença conta. Tirar e pôr de volta erraria se a compra já foi paga (limite usado em zero).
        _mudar_limite_usado(con, nova["cartao_id"], nova["valor"] - antiga["valor"], nova["valor"])
    else:
        _aplicar_no_saldo(con, antiga, -1)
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
    if antiga["externo_id"]:
        # para a próxima sincronização não trazer de volta
        con.execute("INSERT OR IGNORE INTO transacoes_ignoradas (externo_id) VALUES (?)", (antiga["externo_id"],))
    con.execute("DELETE FROM transacoes WHERE id = ?", (id_,))


# --------------------------------------------------------------------- metas
# O valor atual de uma meta é sempre a soma dos aportes. Ele só muda por aporte
# (o valor inicial informado na criação vira o primeiro aporte, sem conta).
def salvar_meta(con, dados, id_=None):
    titulo = _texto(dados, "titulo")
    valor_alvo = _numero(dados, "valorAlvo", minimo=0.01)
    categoria = _categoria(con, _texto(dados, "categoria", obrigatorio=False), "expense")
    data_limite = _data(dados, "dataLimite", obrigatorio=False)
    prioridade = _prioridade(dados)
    if id_ is None:
        valor_inicial = _numero(dados, "valorAtual", obrigatorio=False, minimo=0) or 0
        if valor_inicial > valor_alvo:
            raise ErroDeNegocio("O valor já guardado não pode ser maior que o valor alvo.")
        novo_id = con.execute(
            "INSERT INTO metas (titulo, valor_alvo, valor_atual, categoria, data_limite, prioridade) VALUES (?, ?, ?, ?, ?, ?)",
            (titulo, valor_alvo, valor_inicial, categoria, data_limite, prioridade)).lastrowid
        if valor_inicial > 0:
            con.execute("INSERT INTO aportes_meta (meta_id, conta_id, data, valor) VALUES (?, NULL, ?, ?)",
                        (novo_id, _hoje(), valor_inicial))
        return novo_id
    meta = con.execute("SELECT valor_atual FROM metas WHERE id = ?", (id_,)).fetchone()
    if meta is None:
        raise ErroDeNegocio("Registro não encontrado.", 404)
    if valor_alvo < meta["valor_atual"]:
        raise ErroDeNegocio(f"O valor alvo não pode ser menor que o já guardado ({_brl(meta['valor_atual'])}).")
    con.execute(
        "UPDATE metas SET titulo = ?, valor_alvo = ?, categoria = ?, data_limite = ?, prioridade = ? WHERE id = ?",
        (titulo, valor_alvo, categoria, data_limite, prioridade, id_))
    return id_


def apagar_meta(con, id_):
    """Apaga a meta e devolve às contas o dinheiro que saiu delas em aportes."""
    _existe(con, "metas", id_)
    devolvido = 0.0
    for a in con.execute("SELECT conta_id, SUM(valor) AS total FROM aportes_meta "
                         "WHERE meta_id = ? AND conta_id IS NOT NULL GROUP BY conta_id", (id_,)).fetchall():
        con.execute("UPDATE contas SET saldo = round(saldo + ?, 2) WHERE id = ?", (a["total"], a["conta_id"]))
        devolvido += a["total"]
    con.execute("DELETE FROM metas WHERE id = ?", (id_,))  # os aportes saem junto (ON DELETE CASCADE)
    return round(devolvido, 2)


def aportar_meta(con, meta_id, dados):
    """Tira o dinheiro da conta e soma na meta, sem passar do valor alvo nem do saldo da conta."""
    meta = con.execute("SELECT valor_alvo, valor_atual FROM metas WHERE id = ?", (meta_id,)).fetchone()
    if meta is None:
        raise ErroDeNegocio("Meta não encontrada.", 404)
    valor = _numero(dados, "valor", minimo=0.01)
    conta_id = _inteiro(dados, "contaId")
    if conta_id is None:
        raise ErroDeNegocio("Escolha a conta de onde sai o aporte.")
    conta = con.execute("SELECT saldo FROM contas WHERE id = ?", (conta_id,)).fetchone()
    if conta is None:
        raise ErroDeNegocio("Conta não encontrada.", 404)
    aplicado = round(min(valor, max(0, meta["valor_alvo"] - meta["valor_atual"])), 2)
    if aplicado <= 0:
        raise ErroDeNegocio("Essa meta já foi atingida.")
    if aplicado > conta["saldo"] + 0.001:
        raise ErroDeNegocio(f"Saldo insuficiente na conta: disponível {_brl(max(0, conta['saldo']))}.")
    con.execute("UPDATE contas SET saldo = round(saldo - ?, 2) WHERE id = ?", (aplicado, conta_id))
    con.execute("UPDATE metas SET valor_atual = round(valor_atual + ?, 2) WHERE id = ?", (aplicado, meta_id))
    con.execute("INSERT INTO aportes_meta (meta_id, conta_id, data, valor) VALUES (?, ?, ?, ?)",
                (meta_id, conta_id, _hoje(), aplicado))
    return aplicado


# -------------------------------------------------------- compras planejadas
def salvar_planejada(con, dados, id_=None):
    valores = (
        _texto(dados, "nome"),
        _categoria(con, _texto(dados, "categoria", obrigatorio=False), "expense"),
        _numero(dados, "valorEstimado", obrigatorio=False, minimo=0),
        _data(dados, "dataDesejada", obrigatorio=False),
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
    # Só troca o banco pelos dados antigos se eles tiverem pelo menos uma conta:
    # um pedido vazio ou malformado nunca apaga o que está gravado.
    if not isinstance(dados.get("contas"), list) or not dados["contas"]:
        raise ErroDeNegocio("Não há dados antigos para migrar.")

    for tabela in ("pagamentos_fatura", "aportes_meta", "transacoes", "metas", "compras_planejadas", "compras_rapidas",
                   "contas", "cartoes"):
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
