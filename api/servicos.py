"""Regras de negócio da v2. Cada função recebe uma sessão aberta (Banco.transacao())
e faz o trabalho inteiro dentro dela: se algo falhar, nada é gravado.

Toda sessão sabe de quem são os dados (s.info["usuario_id"], posto por Banco.transacao):
cada consulta filtra por esse usuário e cada linha nova é gravada com ele. Um id de outro
usuário se comporta como um id que não existe (404), sem dizer que ele existe.

As respostas têm o mesmo formato da v1 (backend/repositorio.py), em reais, para o
front-end funcionar com as duas. As regras novas estão marcadas com o item do relatório.
"""
from datetime import date, datetime

from pydantic import ValidationError
from sqlalchemy import case, delete, func, select, update

from . import esquemas as e
from .dinheiro import brl, para_reais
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


class ErroDeNegocio(Exception):
    """Vira {"erro": mensagem} com o status dado."""

    def __init__(self, mensagem, status=400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def hoje():
    return date.today()


def uid(s):
    """Dono dos dados desta sessão. Sem dono definido é erro de programação, nunca "todos"."""
    return s.info["usuario_id"]


# ----------------------------------------------------------------- utilidades
def ler_config(s, chave):
    linha = s.get(Configuracao, (uid(s), chave))
    return linha.valor if linha else None


def gravar_config(s, chave, valor):
    linha = s.get(Configuracao, (uid(s), chave))
    if linha:
        linha.valor = str(valor)
    else:
        s.add(Configuracao(usuario_id=uid(s), chave=chave, valor=str(valor)))
    s.flush()


ID_MAXIMO = 2 ** 31 - 1  # maior id possível (INTEGER do PostgreSQL); acima disso o registro não existe


def _buscar(s, modelo, id_, travar=False, mensagem="Registro não encontrado."):
    obj = s.get(modelo, id_, with_for_update=travar) if id_ is not None and 0 < id_ <= ID_MAXIMO else None
    if obj is None or obj.usuario_id != uid(s):
        raise ErroDeNegocio(mensagem, 404)
    return obj


def _categoria(s, chave, tipo=None):
    if chave is None:
        return None
    cat = s.get(Categoria, (uid(s), chave))
    if cat is None:
        raise ErroDeNegocio("Categoria não encontrada.")
    if tipo is not None and cat.tipo != tipo:
        raise ErroDeNegocio("Essa categoria é de receita, não de despesa." if tipo == "expense"
                            else "Essa categoria é de despesa, não de receita.")
    return chave


def _iso(d):
    return d.isoformat() if d else None


# ------------------------------------------------------------------- leitura
def total_metas(s):
    """valor guardado de cada meta = soma dos aportes (item 12)."""
    # int(): no PostgreSQL a soma de BIGINT volta como Decimal
    return {m: int(t) for m, t in s.execute(select(AporteMeta.meta_id, func.sum(AporteMeta.valor_centavos))
                                            .where(AporteMeta.usuario_id == uid(s)).group_by(AporteMeta.meta_id))}


def estado(s, situacao_sincronizacao):
    u = uid(s)
    contas = [{"id": c.id, "nome": c.nome, "saldo": para_reais(c.saldo_centavos),
               "saldoInicial": para_reais(c.saldo_inicial_centavos), "sincronizada": c.externo_id is not None}
              for c in s.scalars(select(Conta).where(Conta.usuario_id == u).order_by(Conta.id))]
    pagamentos = {}
    for p in s.scalars(select(PagamentoFatura).where(PagamentoFatura.usuario_id == u)
                       .order_by(PagamentoFatura.data, PagamentoFatura.id)):
        pagamentos.setdefault(p.cartao_id, []).append(
            {"id": p.id, "data": p.data.isoformat(), "valor": para_reais(p.valor_centavos), "contaId": p.conta_id})
    cartoes = [{"id": c.id, "nome": c.nome, "limiteTotal": para_reais(c.limite_total_centavos),
                "limiteUsado": para_reais(c.limite_usado_centavos), "fechamento": c.fechamento,
                "vencimento": c.vencimento, "sincronizada": c.externo_id is not None, "pagamentos": pagamentos.get(c.id, [])}
               for c in s.scalars(select(Cartao).where(Cartao.usuario_id == u).order_by(Cartao.id))]
    categorias = [{"key": c.chave, "label": c.nome, "color": c.cor, "limiteMensal": para_reais(c.limite_mensal_centavos)}
                  for c in s.scalars(select(Categoria).where(Categoria.usuario_id == u, Categoria.tipo == "expense")
                                .order_by(Categoria.ordem, Categoria.chave))]
    transacoes = [{"id": t.id, "titulo": t.titulo, "data": t.data.isoformat(), "categoria": t.categoria, "tipo": t.tipo,
                   "valor": para_reais(t.valor_centavos), "origemTipo": "conta" if t.conta_id is not None else "cartao",
                   "origemId": t.conta_id if t.conta_id is not None else t.cartao_id, "sincronizada": t.externo_id is not None}
                  for t in s.scalars(select(Transacao).where(Transacao.usuario_id == u).order_by(Transacao.data, Transacao.id))]
    aportes = {}
    for a in s.scalars(select(AporteMeta).where(AporteMeta.usuario_id == u).order_by(AporteMeta.data, AporteMeta.id)):
        aportes.setdefault(a.meta_id, []).append({"data": a.data.isoformat(), "valor": para_reais(a.valor_centavos)})
    totais = total_metas(s)
    metas = [{"id": m.id, "titulo": m.titulo, "valorAlvo": para_reais(m.valor_alvo_centavos),
              "valorAtual": para_reais(totais.get(m.id, 0)), "categoria": m.categoria, "dataLimite": _iso(m.data_limite),
              "prioridade": m.prioridade, "aportes": aportes.get(m.id, [])}
             for m in s.scalars(select(Meta).where(Meta.usuario_id == u).order_by(Meta.id))]
    planejadas = [{"id": p.id, "nome": p.nome, "categoria": p.categoria, "valorEstimado": para_reais(p.valor_estimado_centavos),
                   "dataDesejada": _iso(p.data_desejada), "prioridade": p.prioridade, "comprado": bool(p.comprado)}
                  for p in s.scalars(select(CompraPlanejada).where(CompraPlanejada.usuario_id == u).order_by(CompraPlanejada.id))]
    rapidas = [{"id": q.id, "nome": q.nome, "quantidade": q.quantidade, "valorReal": para_reais(q.valor_real_centavos),
                "marcado": bool(q.marcado)}
               for q in s.scalars(select(CompraRapida).where(CompraRapida.usuario_id == u).order_by(CompraRapida.id))]
    return {"contas": contas, "cartoes": cartoes, "categorias": categorias, "transacoes": transacoes, "metas": metas,
            "comprasPlanejadas": planejadas, "comprasRapidas": rapidas,
            "precisaMigrarLocalStorage": ler_config(s, "migrado_localstorage") is None,
            "sincronizacao": situacao_sincronizacao(s)}


# -------------------------------------------------------------------- contas
def salvar_conta(s, d: e.ContaEntrada, id_=None):
    """Saldo inicial separado das transações (item 13 / D5)."""
    if d.saldo is None and d.saldoInicial is None:
        raise ErroDeNegocio("O campo 'saldo' é obrigatório.")
    if id_ is None:
        inicial = d.saldoInicial if d.saldoInicial is not None else d.saldo
        conta = Conta(usuario_id=uid(s), nome=d.nome, saldo_inicial_centavos=inicial, saldo_centavos=inicial)
        s.add(conta)
        s.flush()
        return conta.id
    conta = _buscar(s, Conta, id_, travar=True)
    conta.nome = d.nome
    if d.saldoInicial is not None:
        # muda o inicial: o efeito das transações continua o mesmo
        conta.saldo_centavos += d.saldoInicial - conta.saldo_inicial_centavos
        conta.saldo_inicial_centavos = d.saldoInicial
    elif d.saldo is not None:
        # a tela antiga manda o saldo atual: acerta o inicial pela diferença
        conta.saldo_inicial_centavos += d.saldo - conta.saldo_centavos
        conta.saldo_centavos = d.saldo
    return id_


def apagar_conta(s, id_):
    conta = _buscar(s, Conta, id_, travar=True)
    if s.scalar(select(Transacao.id).where(Transacao.conta_id == id_, Transacao.usuario_id == uid(s)).limit(1)) is not None:
        raise ErroDeNegocio("Essa conta tem transações. Apague ou mude as transações antes.", 409)
    s.delete(conta)


# ------------------------------------------------------------------- cartões
def salvar_cartao(s, d: e.CartaoEntrada, id_=None):
    if not (1 <= d.fechamento <= 31 and 1 <= d.vencimento <= 31):
        raise ErroDeNegocio("Os dias de fechamento e vencimento precisam estar entre 1 e 31.")
    usado = d.limiteUsado or 0
    if usado > d.limiteTotal:
        raise ErroDeNegocio("O limite utilizado não pode ser maior que o limite total.")
    if id_ is None:
        cartao = Cartao(usuario_id=uid(s), nome=d.nome, limite_total_centavos=d.limiteTotal, limite_usado_centavos=usado,
                        fechamento=d.fechamento, vencimento=d.vencimento)
        s.add(cartao)
        s.flush()
        return cartao.id
    cartao = _buscar(s, Cartao, id_, travar=True)
    cartao.nome, cartao.limite_total_centavos, cartao.limite_usado_centavos = d.nome, d.limiteTotal, usado
    cartao.fechamento, cartao.vencimento = d.fechamento, d.vencimento
    return id_


def apagar_cartao(s, id_):
    cartao = _buscar(s, Cartao, id_, travar=True)
    if s.scalar(select(Transacao.id).where(Transacao.cartao_id == id_, Transacao.usuario_id == uid(s)).limit(1)) is not None:
        raise ErroDeNegocio("Esse cartão tem transações. Apague ou mude as transações antes.", 409)
    s.delete(cartao)  # os pagamentos saem junto (ON DELETE CASCADE)


def pagar_fatura(s, cartao_id, d: e.PagamentoEntrada):
    """Tira o dinheiro da conta e libera o limite do cartão. Pode ser parcial, nunca maior que o utilizado.
    Como numa despesa comum, a conta pode ficar negativa (o pagamento já aconteceu no banco)."""
    cartao = _buscar(s, Cartao, cartao_id, travar=True, mensagem="Cartão não encontrado.")
    if cartao.externo_id:
        raise ErroDeNegocio("Esse cartão vem do banco: o pagamento aparece sozinho na próxima sincronização.")
    if d.contaId is None:
        raise ErroDeNegocio("Escolha a conta de onde sai o pagamento.")
    conta = _buscar(s, Conta, d.contaId, travar=True)
    if cartao.limite_usado_centavos <= 0:
        raise ErroDeNegocio("Esse cartão não tem fatura em aberto.")
    if d.valor > cartao.limite_usado_centavos:
        raise ErroDeNegocio("O pagamento não pode ser maior que o valor utilizado do cartão "
                            f"({brl(cartao.limite_usado_centavos)}).")
    conta.saldo_centavos -= d.valor
    cartao.limite_usado_centavos -= d.valor
    pagamento = PagamentoFatura(usuario_id=uid(s), cartao_id=cartao.id, conta_id=conta.id, data=d.data or hoje(),
                                valor_centavos=d.valor)
    s.add(pagamento)
    s.flush()
    return pagamento.id


def desfazer_pagamento(s, cartao_id, id_):
    """Apaga um pagamento lançado errado: o dinheiro volta para a conta e o limite volta a ficar usado."""
    # o cartão travado põe em fila dois pedidos iguais: o segundo já não encontra o pagamento
    cartao = _buscar(s, Cartao, cartao_id, travar=True, mensagem="Pagamento não encontrado.")
    pagamento = _buscar(s, PagamentoFatura, id_, travar=True, mensagem="Pagamento não encontrado.")
    if pagamento.cartao_id != cartao.id:
        raise ErroDeNegocio("Pagamento não encontrado.", 404)
    usado = max(0, cartao.limite_usado_centavos) + pagamento.valor_centavos
    if usado > cartao.limite_total_centavos:
        raise ErroDeNegocio("Desfazer esse pagamento faria o cartão passar do limite. Apague antes as compras feitas depois dele.", 409)
    cartao.limite_usado_centavos = usado
    if pagamento.conta_id is not None:
        _buscar(s, Conta, pagamento.conta_id, travar=True).saldo_centavos += pagamento.valor_centavos
    s.delete(pagamento)


def atualizar_limite_categoria(s, chave, d: e.LimiteCategoriaEntrada):
    cat = s.get(Categoria, (uid(s), chave))
    if cat is None or cat.tipo != "expense":
        raise ErroDeNegocio("Categoria não encontrada.", 404)
    cat.limite_mensal_centavos = d.limiteMensal


# ---------------------------------------------------------------- transações
def _ler_transacao(d: e.TransacaoEntrada):
    if d.tipo not in ("income", "expense"):
        raise ErroDeNegocio("Tipo de transação inválido.")
    if d.origemTipo not in ("conta", "cartao") or d.origemId is None:
        raise ErroDeNegocio("Escolha a conta ou o cartão da transação.")
    if d.tipo == "income" and d.origemTipo == "cartao":
        raise ErroDeNegocio("Receitas entram numa conta, não no cartão de crédito.")
    if not 0 < d.origemId <= ID_MAXIMO:
        raise ErroDeNegocio("A conta ou o cartão escolhido não existe.")
    return {"titulo": d.titulo, "data": d.data, "categoria": d.categoria, "tipo": d.tipo, "valor_centavos": d.valor,
            "conta_id": d.origemId if d.origemTipo == "conta" else None,
            "cartao_id": d.origemId if d.origemTipo == "cartao" else None}


def _aplicar_no_saldo(s, tx, fator):
    """fator = +1 ao lançar, -1 ao desfazer. UPDATE atômico (vale no SQLite e no PostgreSQL).

    Transação vinda do banco (externo_id) não mexe em nada: o saldo e o limite usado
    dessas contas/cartões vêm prontos da sincronização."""
    if tx.get("externo_id"):
        return
    if tx["cartao_id"] is not None:
        return _mudar_limite_usado(s, tx["cartao_id"], tx["valor_centavos"] * fator, tx["valor_centavos"])
    delta = tx["valor_centavos"] if tx["tipo"] == "income" else -tx["valor_centavos"]
    linha = s.execute(update(Conta).where(Conta.id == tx["conta_id"], Conta.usuario_id == uid(s))
                      .values(saldo_centavos=Conta.saldo_centavos + delta * fator).returning(Conta.id)).first()
    if linha is None:
        raise ErroDeNegocio("A conta ou o cartão escolhido não existe.")
    s.expire_all()  # o objeto em memória (se houver) passa a ler o valor novo


def _mudar_limite_usado(s, cartao_id, delta, valor):
    """Soma delta ao limite usado, que nunca fica abaixo de zero: apagar ou diminuir uma compra
    de fatura já paga não libera limite de novo. valor é o da compra, para a mensagem de erro."""
    usado = Cartao.limite_usado_centavos
    novo = case((usado > 0, usado), else_=0) + delta
    linha = s.execute(update(Cartao).where(Cartao.id == cartao_id, Cartao.usuario_id == uid(s))
                      .values(limite_usado_centavos=case((novo > 0, novo), else_=0))
                      .returning(Cartao.limite_total_centavos, Cartao.limite_usado_centavos)).first()
    if linha is None:
        raise ErroDeNegocio("A conta ou o cartão escolhido não existe.")
    if delta > 0 and linha[1] > linha[0]:
        disponivel = linha[0] - (linha[1] - valor)
        raise ErroDeNegocio(f"Limite insuficiente no cartão: disponível {brl(max(0, disponivel))}.")
    s.expire_all()  # o objeto em memória (se houver) passa a ler o valor novo


def _como_dict(t: Transacao):
    return {c: getattr(t, c) for c in ("titulo", "data", "categoria", "tipo", "valor_centavos", "conta_id", "cartao_id", "externo_id")}


def criar_transacao(s, d: e.TransacaoEntrada):
    tx = _ler_transacao(d)
    _categoria(s, tx["categoria"], tx["tipo"])
    _aplicar_no_saldo(s, tx, +1)
    nova = Transacao(usuario_id=uid(s), **tx)
    s.add(nova)
    s.flush()
    return nova.id


def atualizar_transacao(s, id_, d: e.TransacaoEntrada):
    antiga = _buscar(s, Transacao, id_, travar=True, mensagem="Transação não encontrada.")
    antiga_d = _como_dict(antiga)
    nova = _ler_transacao(d)
    _categoria(s, nova["categoria"], nova["tipo"])
    if antiga_d["externo_id"]:
        if any(nova[c] != antiga_d[c] for c in ("data", "tipo", "conta_id", "cartao_id", "valor_centavos")):
            raise ErroDeNegocio("Transação que veio do banco só pode mudar título e categoria.")
        nova["externo_id"] = antiga_d["externo_id"]
    if not antiga_d["externo_id"] and nova["cartao_id"] is not None and nova["cartao_id"] == antiga_d["cartao_id"]:
        # mesmo cartão: só a diferença conta. Tirar e pôr de volta erraria se a compra já foi paga (limite usado em zero).
        _mudar_limite_usado(s, nova["cartao_id"], nova["valor_centavos"] - antiga_d["valor_centavos"], nova["valor_centavos"])
    else:
        _aplicar_no_saldo(s, antiga_d, -1)
        _aplicar_no_saldo(s, nova, +1)
    valores = {k: v for k, v in nova.items() if k != "externo_id"}
    s.execute(update(Transacao).where(Transacao.id == id_, Transacao.usuario_id == uid(s)).values(**valores))
    return id_


def apagar_transacao(s, id_):
    # DELETE ... RETURNING primeiro: em pedidos simultâneos só um apaga e só esse estorna (item 1).
    if not 0 < id_ <= ID_MAXIMO:
        raise ErroDeNegocio("Transação não encontrada.", 404)
    linha = s.execute(delete(Transacao).where(Transacao.id == id_, Transacao.usuario_id == uid(s)).returning(
        Transacao.tipo, Transacao.valor_centavos, Transacao.conta_id, Transacao.cartao_id, Transacao.externo_id)).first()
    if linha is None:
        raise ErroDeNegocio("Transação não encontrada.", 404)
    antiga = dict(linha._mapping)
    _aplicar_no_saldo(s, antiga, -1)
    if antiga["externo_id"] and s.get(TransacaoIgnorada, (uid(s), antiga["externo_id"])) is None:
        s.add(TransacaoIgnorada(usuario_id=uid(s), externo_id=antiga["externo_id"]))


# --------------------------------------------------------------------- metas
def salvar_meta(s, d: e.MetaEntrada, id_=None):
    categoria = _categoria(s, d.categoria, "expense")
    if id_ is None:
        try:
            inicial = e.ValorInicialMeta.model_validate({"valorAtual": d.valorAtual}).valorAtual or 0
        except ValidationError as erro:
            raise ErroDeNegocio(erro.errors()[0]["msg"]) from erro
        if inicial > d.valorAlvo:
            raise ErroDeNegocio("O valor já guardado não pode ser maior que o valor alvo.")
        meta = Meta(usuario_id=uid(s), titulo=d.titulo, valor_alvo_centavos=d.valorAlvo, categoria=categoria, data_limite=d.dataLimite,
                    prioridade=d.prioridade)
        s.add(meta)
        s.flush()
        if inicial > 0:  # o valor já guardado vira o primeiro aporte, sem conta
            s.add(AporteMeta(usuario_id=uid(s), meta_id=meta.id, conta_id=None, data=hoje(), valor_centavos=inicial))
        return meta.id
    meta = _buscar(s, Meta, id_, travar=True)
    guardado = total_metas(s).get(id_, 0)
    if d.valorAlvo < guardado:
        raise ErroDeNegocio(f"O valor alvo não pode ser menor que o já guardado ({brl(guardado)}).")
    meta.titulo, meta.valor_alvo_centavos, meta.categoria = d.titulo, d.valorAlvo, categoria
    meta.data_limite, meta.prioridade = d.dataLimite, d.prioridade
    return id_


def apagar_meta(s, id_, d: e.ApagarMetaEntrada):
    """Devolve às contas o que saiu delas. Com aportes, pede confirmação explícita (item 11)."""
    meta = _buscar(s, Meta, id_, travar=True)
    guardado = total_metas(s).get(id_, 0)
    if guardado > 0 and not d.confirmar:
        raise ErroDeNegocio(f"Essa meta tem {brl(guardado)} guardados. Confirme para apagar: o que saiu das contas volta para elas.", 409)
    devolvido = 0
    por_conta = s.execute(select(AporteMeta.conta_id, func.sum(AporteMeta.valor_centavos))
                          .where(AporteMeta.meta_id == id_, AporteMeta.usuario_id == uid(s), AporteMeta.conta_id.is_not(None))
                          .group_by(AporteMeta.conta_id)).all()
    for conta_id, total in por_conta:
        total = int(total)
        # a conta pode ser de outro usuário? Não: o aporte só sai de conta do mesmo dono (aportar_meta)
        s.execute(update(Conta).where(Conta.id == conta_id, Conta.usuario_id == uid(s))
                  .values(saldo_centavos=Conta.saldo_centavos + total))
        devolvido += total
    s.execute(delete(AporteMeta).where(AporteMeta.meta_id == id_, AporteMeta.usuario_id == uid(s)))
    s.delete(meta)
    return para_reais(devolvido)


def aportar_meta(s, meta_id, d: e.AporteEntrada):
    """Tira da conta e põe na meta, sem passar do alvo nem do saldo da conta.
    Política (item 14): aporte nunca deixa a conta negativa; conta já negativa não aporta."""
    meta = _buscar(s, Meta, meta_id, travar=True, mensagem="Meta não encontrada.")
    if d.contaId is None:
        raise ErroDeNegocio("Escolha a conta de onde sai o aporte.")
    conta = _buscar(s, Conta, d.contaId, travar=True, mensagem="Conta não encontrada.")
    guardado = total_metas(s).get(meta_id, 0)
    aplicado = min(d.valor, max(0, meta.valor_alvo_centavos - guardado))
    if aplicado <= 0:
        raise ErroDeNegocio("Essa meta já foi atingida.")
    if aplicado > conta.saldo_centavos:
        raise ErroDeNegocio(f"Saldo insuficiente na conta: disponível {brl(max(0, conta.saldo_centavos))}.")
    conta.saldo_centavos -= aplicado
    s.add(AporteMeta(usuario_id=uid(s), meta_id=meta_id, conta_id=conta.id, data=hoje(), valor_centavos=aplicado))
    return para_reais(aplicado)


# -------------------------------------------------------- compras planejadas
def salvar_planejada(s, d: e.PlanejadaEntrada, id_=None):
    valores = dict(nome=d.nome, categoria=_categoria(s, d.categoria, "expense"), valor_estimado_centavos=d.valorEstimado,
                   data_desejada=d.dataDesejada, prioridade=d.prioridade, comprado=d.comprado)
    if id_ is None:
        p = CompraPlanejada(usuario_id=uid(s), **valores)
        s.add(p)
        s.flush()
        return p.id
    p = _buscar(s, CompraPlanejada, id_)
    for k, v in valores.items():
        setattr(p, k, v)
    return id_


def alternar_planejada(s, id_):
    p = _buscar(s, CompraPlanejada, id_, travar=True)
    p.comprado = not p.comprado


def apagar_planejada(s, id_):
    s.delete(_buscar(s, CompraPlanejada, id_))


# ------------------------------------------------------------ lista rápida
def criar_rapida(s, d: e.RapidaEntrada):
    if d.quantidade < 1:
        raise ErroDeNegocio("A quantidade precisa ser pelo menos 1.")
    q = CompraRapida(usuario_id=uid(s), nome=d.nome, quantidade=d.quantidade)
    s.add(q)
    s.flush()
    return q.id


def atualizar_rapida(s, id_, d: e.RapidaAtualizacao):
    q = _buscar(s, CompraRapida, id_)
    if "valorReal" in d.model_fields_set:
        q.valor_real_centavos = d.valorReal
    if "marcado" in d.model_fields_set:
        q.marcado = d.marcado


def apagar_rapida(s, id_):
    s.delete(_buscar(s, CompraRapida, id_))


def finalizar_rapidas(s, d: e.FinalizarRapidasEntrada):
    marcados = (CompraRapida.usuario_id == uid(s), CompraRapida.marcado.is_(True))
    total = int(s.scalar(select(func.coalesce(func.sum(CompraRapida.valor_real_centavos), 0)).where(*marcados)))
    if total <= 0:
        raise ErroDeNegocio("Nenhum valor informado.")
    criar_transacao(s, e.TransacaoEntrada.model_validate({
        "titulo": d.titulo or "Compras do mercado", "data": hoje().isoformat(), "categoria": d.categoria,
        "tipo": "expense", "valor": total / 100, "origemTipo": d.origemTipo, "origemId": d.origemId}))
    s.execute(delete(CompraRapida).where(CompraRapida.usuario_id == uid(s), CompraRapida.marcado.is_(True)))
    return para_reais(total)


# ------------------------------------------- migração única do localStorage
def migrar_localstorage(s, dados):
    """Troca os dados de exemplo pelos da versão antiga do navegador. Só uma vez.
    O valor guardado das metas é recalculado pelos aportes (item 12)."""
    if ler_config(s, "migrado_localstorage") is not None:
        raise ErroDeNegocio("Os dados do navegador já foram migrados.", 409)
    if not isinstance(dados.get("contas"), list) or not dados["contas"]:
        raise ErroDeNegocio("Não há dados antigos para migrar.")
    from .migracao_v1 import importar_localstorage
    ignoradas = importar_localstorage(s, dados)
    gravar_config(s, "migrado_localstorage", hoje().isoformat())
    return ignoradas


def marcar_sem_migracao(s):
    if ler_config(s, "migrado_localstorage") is None:
        gravar_config(s, "migrado_localstorage", "nada")


# ------------------------------------------------------- sincronização (Pluggy)
def situacao_sincronizacao(s, configurada):
    ultima = s.scalar(select(Sincronizacao).where(Sincronizacao.usuario_id == uid(s)).order_by(Sincronizacao.id.desc()).limit(1))
    return {"configurada": configurada(),
            "ultima": None if ultima is None else {
                "quando": ultima.data_hora.strftime("%Y-%m-%d %H:%M:%S"), "novas": ultima.novas,
                "avisos": ultima.avisos.split("\n") if ultima.avisos else []}}


def gravar_sincronizacao(s, coletado, categoria_local, pular):
    """Mesmas regras de backend/sincronizacao.py, nas tabelas da v2."""
    from .dinheiro import para_centavos
    contas, cartoes = {}, {}
    for c in coletado["contas"]:
        conta = s.scalar(select(Conta).where(Conta.usuario_id == uid(s), Conta.externo_id == c["externoId"]))
        saldo = para_centavos(c["saldo"])
        if conta is None:
            conta = Conta(usuario_id=uid(s), nome=c["nome"], saldo_inicial_centavos=saldo, saldo_centavos=saldo, externo_id=c["externoId"])
            s.add(conta)
            s.flush()
        else:
            conta.saldo_centavos = saldo
        contas[c["externoId"]] = conta.id
    for c in coletado["cartoes"]:
        cartao = s.scalar(select(Cartao).where(Cartao.usuario_id == uid(s), Cartao.externo_id == c["externoId"]))
        total, usado = para_centavos(c["limiteTotal"]), para_centavos(c["limiteUsado"])
        if cartao is None:
            cartao = Cartao(usuario_id=uid(s), nome=c["nome"], limite_total_centavos=total, limite_usado_centavos=usado,
                            fechamento=c["fechamento"], vencimento=c["vencimento"], externo_id=c["externoId"])
            s.add(cartao)
            s.flush()
        else:
            cartao.limite_total_centavos, cartao.limite_usado_centavos = total, usado
        cartoes[c["externoId"]] = cartao.id
    u = uid(s)
    existentes = dict(s.execute(select(Categoria.chave, Categoria.tipo).where(Categoria.usuario_id == u)).all())
    ignoradas = set(s.scalars(select(TransacaoIgnorada.externo_id).where(TransacaoIgnorada.usuario_id == u)))
    ja_existem = set(s.scalars(select(Transacao.externo_id).where(Transacao.usuario_id == u, Transacao.externo_id.is_not(None))))
    novas = 0
    for t in coletado["transacoes"]:
        if t["externoId"] in ignoradas or t["externoId"] in ja_existem or not t.get("data"):
            continue
        categoria = categoria_local(t, existentes)
        if categoria == pular:
            continue
        conta_id = contas.get(t["externoOrigem"]) if t["origem"] == "conta" else None
        cartao_id = cartoes.get(t["externoOrigem"]) if t["origem"] == "cartao" else None
        if conta_id is None and cartao_id is None:
            continue
        s.add(Transacao(usuario_id=u, titulo=t["titulo"], data=date.fromisoformat(t["data"]), categoria=categoria, tipo=t["tipo"],
                        valor_centavos=para_centavos(t["valor"]), conta_id=conta_id, cartao_id=cartao_id,
                        externo_id=t["externoId"]))
        ja_existem.add(t["externoId"])
        novas += 1
    agora = datetime.now().replace(microsecond=0)
    s.add(Sincronizacao(usuario_id=u, data_hora=agora, novas=novas, avisos="\n".join(coletado.get("avisos") or []) or None))
    gravar_config(s, "pluggy_ultima_data", agora.date().isoformat())
    return {"novas": novas, "contas": len(contas), "cartoes": len(cartoes), "avisos": coletado.get("avisos") or []}
