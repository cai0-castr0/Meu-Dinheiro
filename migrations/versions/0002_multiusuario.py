"""Multiusuário (Fase 5B): tabela usuarios e usuario_id em todas as tabelas de dados.

O que já existe no banco passa a ser do usuário 1, o "local" (sem email nem senha), que
é o único usado no MODO=local. Por isso o uso pessoal continua igual depois da migração.

Mudanças de chave: categorias, configuracao e transacoes_ignoradas passam a ter chave
(usuario_id, chave); as referências à categoria viram chave estrangeira composta
(usuario_id, categoria); o externo_id da sincronização fica único por usuário.

Como o SQLite não muda chave primária com ALTER TABLE, a migração faz igual nos dois
bancos: lê as linhas, recria as tabelas com o desenho novo e grava de volta, tudo numa
transação só (se algo falhar, o banco fica como estava). Os contadores de id (sequências)
são preservados, para nenhum id apagado voltar a ser usado.

downgrade() faz o caminho inverso e só aceita banco com um usuário (o local): com
outros usuários, os dados deles não teriam para onde ir, então ele recusa.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21
"""
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

USUARIO_LOCAL = 1
# ordem de criação (quem é referenciado vem antes); apagar é na ordem inversa
ORDEM = ("configuracao", "categorias", "contas", "cartoes", "metas", "transacoes", "aportes_meta",
         "compras_planejadas", "compras_rapidas", "sincronizacoes", "transacoes_ignoradas")
COM_ID = ("contas", "cartoes", "metas", "transacoes", "aportes_meta", "compras_planejadas", "compras_rapidas", "sincronizacoes")
PRIORIDADES = "prioridade IN ('Alta', 'Média', 'Baixa')"


def _tabelas(md, multi):
    """O desenho de cada tabela antes (multi=False, igual à 0001) e depois (multi=True)."""
    auto = {"sqlite_autoincrement": True}

    def dono():
        return [sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="CASCADE"),
                          nullable=False, index=True)] if multi else []

    def externo(tabela):
        if multi:
            return [sa.Column("externo_id", sa.String(120)),
                    sa.UniqueConstraint("usuario_id", "externo_id", name=f"uq_{tabela}_externo_id")]
        return [sa.Column("externo_id", sa.String(120), unique=True)]

    def categoria(tabela, nula):
        col = sa.Column("categoria", sa.String(60), nullable=nula, index=(tabela == "transacoes"))
        if multi:
            return [col, sa.ForeignKeyConstraint(["usuario_id", "categoria"], ["categorias.usuario_id", "categorias.chave"],
                                                 name=f"fk_{tabela}_categoria")]
        return [col, sa.ForeignKeyConstraint(["categoria"], ["categorias.chave"])]

    def chave(*colunas):
        return [sa.PrimaryKeyConstraint(*((["usuario_id"] if multi else []) + list(colunas)))]

    t = {}
    t["configuracao"] = sa.Table("configuracao", md, *dono(), sa.Column("chave", sa.String(60), nullable=False),
                                 sa.Column("valor", sa.Text(), nullable=False), *chave("chave"))
    t["categorias"] = sa.Table(
        "categorias", md, *dono(), sa.Column("chave", sa.String(60), nullable=False), sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("cor", sa.String(20)), sa.Column("tipo", sa.String(10), nullable=False),
        sa.Column("limite_mensal_centavos", sa.BigInteger(), nullable=False), sa.Column("ordem", sa.Integer(), nullable=False),
        sa.CheckConstraint("tipo IN ('income', 'expense')", name="ck_categorias_tipo"),
        sa.CheckConstraint("limite_mensal_centavos >= 0", name="ck_categorias_limite"), *chave("chave"))
    t["contas"] = sa.Table(
        "contas", md, sa.Column("id", sa.Integer(), primary_key=True), *dono(), sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("saldo_inicial_centavos", sa.BigInteger(), nullable=False), sa.Column("saldo_centavos", sa.BigInteger(), nullable=False),
        *externo("contas"), sa.CheckConstraint("length(trim(nome)) > 0", name="ck_contas_nome"), **auto)
    t["cartoes"] = sa.Table(
        "cartoes", md, sa.Column("id", sa.Integer(), primary_key=True), *dono(), sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("limite_total_centavos", sa.BigInteger(), nullable=False), sa.Column("limite_usado_centavos", sa.BigInteger(), nullable=False),
        sa.Column("fechamento", sa.Integer(), nullable=False), sa.Column("vencimento", sa.Integer(), nullable=False), *externo("cartoes"),
        sa.CheckConstraint("fechamento BETWEEN 1 AND 31", name="ck_cartoes_fechamento"),
        sa.CheckConstraint("length(trim(nome)) > 0", name="ck_cartoes_nome"),
        sa.CheckConstraint("limite_total_centavos >= 0", name="ck_cartoes_limite"),
        sa.CheckConstraint("vencimento BETWEEN 1 AND 31", name="ck_cartoes_vencimento"), **auto)
    t["metas"] = sa.Table(
        "metas", md, sa.Column("id", sa.Integer(), primary_key=True), *dono(), sa.Column("titulo", sa.String(120), nullable=False),
        sa.Column("valor_alvo_centavos", sa.BigInteger(), nullable=False), *categoria("metas", True),
        sa.Column("data_limite", sa.Date()), sa.Column("prioridade", sa.String(10), nullable=False),
        sa.CheckConstraint(PRIORIDADES, name="ck_metas_prioridade"), sa.CheckConstraint("valor_alvo_centavos > 0", name="ck_metas_alvo"), **auto)
    t["transacoes"] = sa.Table(
        "transacoes", md, sa.Column("id", sa.Integer(), primary_key=True), *dono(), sa.Column("titulo", sa.String(120), nullable=False),
        sa.Column("data", sa.Date(), nullable=False, index=True), *categoria("transacoes", False),
        sa.Column("tipo", sa.String(10), nullable=False), sa.Column("valor_centavos", sa.BigInteger(), nullable=False),
        sa.Column("conta_id", sa.Integer(), sa.ForeignKey("contas.id"), index=True),
        sa.Column("cartao_id", sa.Integer(), sa.ForeignKey("cartoes.id"), index=True), *externo("transacoes"),
        sa.CheckConstraint("tipo IN ('income', 'expense')", name="ck_transacoes_tipo"),
        sa.CheckConstraint("(conta_id IS NULL) <> (cartao_id IS NULL)", name="ck_transacoes_origem"),
        sa.CheckConstraint("valor_centavos > 0", name="ck_transacoes_valor"), **auto)
    t["aportes_meta"] = sa.Table(
        "aportes_meta", md, sa.Column("id", sa.Integer(), primary_key=True), *dono(),
        sa.Column("meta_id", sa.Integer(), sa.ForeignKey("metas.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("conta_id", sa.Integer(), sa.ForeignKey("contas.id", ondelete="SET NULL")),
        sa.Column("data", sa.Date(), nullable=False), sa.Column("valor_centavos", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("valor_centavos > 0", name="ck_aportes_valor"), **auto)
    t["compras_planejadas"] = sa.Table(
        "compras_planejadas", md, sa.Column("id", sa.Integer(), primary_key=True), *dono(), sa.Column("nome", sa.String(120), nullable=False),
        *categoria("compras_planejadas", True), sa.Column("valor_estimado_centavos", sa.BigInteger()),
        sa.Column("data_desejada", sa.Date()), sa.Column("prioridade", sa.String(10), nullable=False),
        sa.Column("comprado", sa.Boolean(), nullable=False), sa.CheckConstraint(PRIORIDADES, name="ck_planejadas_prioridade"), **auto)
    t["compras_rapidas"] = sa.Table(
        "compras_rapidas", md, sa.Column("id", sa.Integer(), primary_key=True), *dono(), sa.Column("nome", sa.String(120), nullable=False),
        sa.Column("quantidade", sa.Integer(), nullable=False), sa.Column("valor_real_centavos", sa.BigInteger()),
        sa.Column("marcado", sa.Boolean(), nullable=False), sa.CheckConstraint("quantidade > 0", name="ck_rapidas_quantidade"), **auto)
    t["sincronizacoes"] = sa.Table(
        "sincronizacoes", md, sa.Column("id", sa.Integer(), primary_key=True), *dono(), sa.Column("data_hora", sa.DateTime(), nullable=False),
        sa.Column("novas", sa.Integer(), nullable=False), sa.Column("avisos", sa.Text()), **auto)
    t["transacoes_ignoradas"] = sa.Table("transacoes_ignoradas", md, *dono(), sa.Column("externo_id", sa.String(120), nullable=False),
                                         *chave("externo_id"))
    return t


def _usuarios(md):
    return sa.Table(
        "usuarios", md, sa.Column("id", sa.Integer(), primary_key=True), sa.Column("email", sa.String(254), unique=True),
        sa.Column("senha_hash", sa.String(255)), sa.Column("visitante", sa.Boolean(), nullable=False),
        sa.Column("criado_em", sa.DateTime(), nullable=False), sa.Column("expira_em", sa.DateTime(), index=True),
        sqlite_autoincrement=True)


# ----------------------------------------------------------------- contadores de id
def _ler_sequencias(con):
    if con.dialect.name == "sqlite":
        existe = con.execute(sa.text("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'")).first()
        return dict(con.execute(sa.text("SELECT name, seq FROM sqlite_sequence")).all()) if existe else {}
    seqs = {}
    for nome in COM_ID:
        seq = con.execute(sa.text("SELECT pg_get_serial_sequence(:t, 'id')"), {"t": nome}).scalar()
        if seq:
            ultimo, chamado = con.execute(sa.text(f"SELECT last_value, is_called FROM {seq}")).one()
            seqs[nome] = ultimo if chamado else 0
    return seqs


def _gravar_sequencias(con, seqs):
    for nome in COM_ID:
        maior = max(seqs.get(nome) or 0, con.execute(sa.text(f"SELECT COALESCE(MAX(id), 0) FROM {nome}")).scalar())
        if con.dialect.name == "sqlite":
            con.execute(sa.text("DELETE FROM sqlite_sequence WHERE name = :t"), {"t": nome})
            if maior:
                con.execute(sa.text("INSERT INTO sqlite_sequence (name, seq) VALUES (:t, :s)"), {"t": nome, "s": maior})
        elif maior:
            con.execute(sa.text("SELECT setval(pg_get_serial_sequence(:t, 'id'), :s)"), {"t": nome, "s": maior})


def _recriar(con, antigas, novas, ajustar):
    """Lê tudo das tabelas `antigas`, recria com o desenho `novas` e grava de volta (ajustar(linha) muda cada linha)."""
    linhas = {n: [dict(r._mapping) for r in con.execute(sa.select(antigas[n]))] for n in ORDEM}
    seqs = _ler_sequencias(con)
    for n in reversed(ORDEM):
        antigas[n].drop(con)
    for n in ORDEM:
        novas[n].create(con)
        if linhas[n]:
            colunas = {c.name for c in novas[n].columns}
            con.execute(novas[n].insert(), [{k: v for k, v in ajustar(linha).items() if k in colunas} for linha in linhas[n]])
    _gravar_sequencias(con, seqs)


def upgrade():
    con = op.get_bind()
    md_antes, md_depois = sa.MetaData(), sa.MetaData()
    usuarios = _usuarios(md_depois)
    usuarios.create(con)
    con.execute(usuarios.insert(), [{"id": USUARIO_LOCAL, "email": None, "senha_hash": None, "visitante": False,
                                     "criado_em": datetime.now().replace(microsecond=0), "expira_em": None}])
    if con.dialect.name == "postgresql":
        con.execute(sa.text("SELECT setval(pg_get_serial_sequence('usuarios', 'id'), 1)"))
    _recriar(con, _tabelas(md_antes, False), _tabelas(md_depois, True), lambda linha: {**linha, "usuario_id": USUARIO_LOCAL})


def downgrade():
    con = op.get_bind()
    md_antes, md_depois = sa.MetaData(), sa.MetaData()
    usuarios = _usuarios(md_depois)
    outros = con.execute(sa.select(sa.func.count()).select_from(usuarios).where(usuarios.c.id != USUARIO_LOCAL)).scalar()
    if outros:
        raise RuntimeError(f"O banco tem {outros} usuário(s) além do local; a versão 0001 só guarda um. "
                           "Apague esses usuários antes de voltar a migração.")
    _recriar(con, _tabelas(md_depois, True), _tabelas(md_antes, False), lambda linha: linha)
    usuarios.drop(con)
