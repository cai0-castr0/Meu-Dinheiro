"""Esquema inicial da API v2 (gerado pelo autogenerate a partir de api/modelos.py e revisado).

Reproduz o esquema da v1 (backend/esquema.sql) com dinheiro em centavos, saldo inicial
separado e metas sem valor_atual (é a soma dos aportes). downgrade() apaga tudo, então
a migração é reversível; para passar um banco da v1 para cá, use scripts/migrar_banco_v1.py.

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""
from alembic import op
import sqlalchemy as sa


revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('cartoes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('limite_total_centavos', sa.BigInteger(), nullable=False),
    sa.Column('limite_usado_centavos', sa.BigInteger(), nullable=False),
    sa.Column('fechamento', sa.Integer(), nullable=False),
    sa.Column('vencimento', sa.Integer(), nullable=False),
    sa.Column('externo_id', sa.String(length=120), nullable=True),
    sa.CheckConstraint('fechamento BETWEEN 1 AND 31', name='ck_cartoes_fechamento'),
    sa.CheckConstraint('length(trim(nome)) > 0', name='ck_cartoes_nome'),
    sa.CheckConstraint('limite_total_centavos >= 0', name='ck_cartoes_limite'),
    sa.CheckConstraint('vencimento BETWEEN 1 AND 31', name='ck_cartoes_vencimento'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('externo_id'),
    sqlite_autoincrement=True
    )
    op.create_table('categorias',
    sa.Column('chave', sa.String(length=60), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('cor', sa.String(length=20), nullable=True),
    sa.Column('tipo', sa.String(length=10), nullable=False),
    sa.Column('limite_mensal_centavos', sa.BigInteger(), nullable=False),
    sa.Column('ordem', sa.Integer(), nullable=False),
    sa.CheckConstraint("tipo IN ('income', 'expense')", name='ck_categorias_tipo'),
    sa.CheckConstraint('limite_mensal_centavos >= 0', name='ck_categorias_limite'),
    sa.PrimaryKeyConstraint('chave')
    )
    op.create_table('compras_rapidas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('quantidade', sa.Integer(), nullable=False),
    sa.Column('valor_real_centavos', sa.BigInteger(), nullable=True),
    sa.Column('marcado', sa.Boolean(), nullable=False),
    sa.CheckConstraint('quantidade > 0', name='ck_rapidas_quantidade'),
    sa.PrimaryKeyConstraint('id'),
    sqlite_autoincrement=True
    )
    op.create_table('configuracao',
    sa.Column('chave', sa.String(length=60), nullable=False),
    sa.Column('valor', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('chave')
    )
    op.create_table('contas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('saldo_inicial_centavos', sa.BigInteger(), nullable=False),
    sa.Column('saldo_centavos', sa.BigInteger(), nullable=False),
    sa.Column('externo_id', sa.String(length=120), nullable=True),
    sa.CheckConstraint('length(trim(nome)) > 0', name='ck_contas_nome'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('externo_id'),
    sqlite_autoincrement=True
    )
    op.create_table('sincronizacoes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('data_hora', sa.DateTime(), nullable=False),
    sa.Column('novas', sa.Integer(), nullable=False),
    sa.Column('avisos', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sqlite_autoincrement=True
    )
    op.create_table('transacoes_ignoradas',
    sa.Column('externo_id', sa.String(length=120), nullable=False),
    sa.PrimaryKeyConstraint('externo_id')
    )
    op.create_table('compras_planejadas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('nome', sa.String(length=120), nullable=False),
    sa.Column('categoria', sa.String(length=60), nullable=True),
    sa.Column('valor_estimado_centavos', sa.BigInteger(), nullable=True),
    sa.Column('data_desejada', sa.Date(), nullable=True),
    sa.Column('prioridade', sa.String(length=10), nullable=False),
    sa.Column('comprado', sa.Boolean(), nullable=False),
    sa.CheckConstraint("prioridade IN ('Alta', 'Média', 'Baixa')", name='ck_planejadas_prioridade'),
    sa.ForeignKeyConstraint(['categoria'], ['categorias.chave'], ),
    sa.PrimaryKeyConstraint('id'),
    sqlite_autoincrement=True
    )
    op.create_table('metas',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('titulo', sa.String(length=120), nullable=False),
    sa.Column('valor_alvo_centavos', sa.BigInteger(), nullable=False),
    sa.Column('categoria', sa.String(length=60), nullable=True),
    sa.Column('data_limite', sa.Date(), nullable=True),
    sa.Column('prioridade', sa.String(length=10), nullable=False),
    sa.CheckConstraint("prioridade IN ('Alta', 'Média', 'Baixa')", name='ck_metas_prioridade'),
    sa.CheckConstraint('valor_alvo_centavos > 0', name='ck_metas_alvo'),
    sa.ForeignKeyConstraint(['categoria'], ['categorias.chave'], ),
    sa.PrimaryKeyConstraint('id'),
    sqlite_autoincrement=True
    )
    op.create_table('transacoes',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('titulo', sa.String(length=120), nullable=False),
    sa.Column('data', sa.Date(), nullable=False),
    sa.Column('categoria', sa.String(length=60), nullable=False),
    sa.Column('tipo', sa.String(length=10), nullable=False),
    sa.Column('valor_centavos', sa.BigInteger(), nullable=False),
    sa.Column('conta_id', sa.Integer(), nullable=True),
    sa.Column('cartao_id', sa.Integer(), nullable=True),
    sa.Column('externo_id', sa.String(length=120), nullable=True),
    sa.CheckConstraint("tipo IN ('income', 'expense')", name='ck_transacoes_tipo'),
    sa.CheckConstraint('(conta_id IS NULL) <> (cartao_id IS NULL)', name='ck_transacoes_origem'),
    sa.CheckConstraint('valor_centavos > 0', name='ck_transacoes_valor'),
    sa.ForeignKeyConstraint(['cartao_id'], ['cartoes.id'], ),
    sa.ForeignKeyConstraint(['categoria'], ['categorias.chave'], ),
    sa.ForeignKeyConstraint(['conta_id'], ['contas.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('externo_id'),
    sqlite_autoincrement=True
    )
    with op.batch_alter_table('transacoes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_transacoes_cartao_id'), ['cartao_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_transacoes_categoria'), ['categoria'], unique=False)
        batch_op.create_index(batch_op.f('ix_transacoes_conta_id'), ['conta_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_transacoes_data'), ['data'], unique=False)

    op.create_table('aportes_meta',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('meta_id', sa.Integer(), nullable=False),
    sa.Column('conta_id', sa.Integer(), nullable=True),
    sa.Column('data', sa.Date(), nullable=False),
    sa.Column('valor_centavos', sa.BigInteger(), nullable=False),
    sa.CheckConstraint('valor_centavos > 0', name='ck_aportes_valor'),
    sa.ForeignKeyConstraint(['conta_id'], ['contas.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['meta_id'], ['metas.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sqlite_autoincrement=True
    )
    with op.batch_alter_table('aportes_meta', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_aportes_meta_meta_id'), ['meta_id'], unique=False)



def downgrade():
    with op.batch_alter_table('aportes_meta', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_aportes_meta_meta_id'))

    op.drop_table('aportes_meta')
    with op.batch_alter_table('transacoes', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_transacoes_data'))
        batch_op.drop_index(batch_op.f('ix_transacoes_conta_id'))
        batch_op.drop_index(batch_op.f('ix_transacoes_categoria'))
        batch_op.drop_index(batch_op.f('ix_transacoes_cartao_id'))

    op.drop_table('transacoes')
    op.drop_table('metas')
    op.drop_table('compras_planejadas')
    op.drop_table('transacoes_ignoradas')
    op.drop_table('sincronizacoes')
    op.drop_table('contas')
    op.drop_table('configuracao')
    op.drop_table('compras_rapidas')
    op.drop_table('categorias')
    op.drop_table('cartoes')
