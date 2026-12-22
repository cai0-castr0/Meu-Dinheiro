"""Pagamento de fatura do cartão: tabela pagamentos_fatura.

Só cria uma tabela nova; nenhuma linha das outras muda. downgrade() apaga a tabela:
os saldos e limites ficam como estão, e só o histórico de pagamentos se perde.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "pagamentos_fatura",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False),
        sa.Column("cartao_id", sa.Integer(), sa.ForeignKey("cartoes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conta_id", sa.Integer(), sa.ForeignKey("contas.id", ondelete="SET NULL")),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("valor_centavos", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("valor_centavos > 0", name="ck_pagamentos_valor"),
        sqlite_autoincrement=True)
    op.create_index("ix_pagamentos_fatura_usuario_id", "pagamentos_fatura", ["usuario_id"])
    op.create_index("ix_pagamentos_fatura_cartao_id", "pagamentos_fatura", ["cartao_id"])


def downgrade():
    op.drop_table("pagamentos_fatura")
