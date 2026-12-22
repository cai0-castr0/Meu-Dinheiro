"""Tabelas da v2 (SQLAlchemy 2, estilo Mapped). As migrações do Alembic
(migrations/versions/) criam exatamente isto; tests/test_migracao_v1_v2.py confere.

Diferenças para a v1 (backend/esquema.sql):
- todo valor em dinheiro é inteiro em centavos (coluna *_centavos, BIGINT: até R$ 1 bilhão cabe folgado);
- contas têm saldo_inicial_centavos; saldo_centavos = inicial + efeito das transações,
  aportes e pagamentos de fatura;
- metas não guardam valor_atual: ele é sempre a soma dos aportes (item 12);
- datas são DATE de verdade (no SQLite viram texto ISO, no PostgreSQL o tipo date);
- (0002) toda tabela de dados tem usuario_id. No MODO=local tudo é do usuário 1 (o "local",
  sem senha); no MODO=demo cada pessoa ou visitante tem os próprios dados. Categorias,
  configuração e transações ignoradas têm chave (usuario_id, chave), e o externo_id da
  sincronização é único por usuário.
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    PrimaryKeyConstraint,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# Como o AUTOINCREMENT da v1: o SQLite nunca reaproveita o id de um registro apagado
# (no PostgreSQL as sequências já funcionam assim).
SEM_REUSO = {"sqlite_autoincrement": True}
USUARIO_LOCAL = 1  # dono de tudo no MODO=local (criado pela migração 0002)


def _dono():
    return mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)


def _categoria_de(tabela):
    """A categoria é do mesmo usuário: chave estrangeira composta (usuario_id, categoria)."""
    return ForeignKeyConstraint(["usuario_id", "categoria"], ["categorias.usuario_id", "categorias.chave"],
                                name=f"fk_{tabela}_categoria")


class Usuario(Base):
    """MODO=demo: quem tem login (email + senha com argon2) ou é visitante (expira em 24 h)."""
    __tablename__ = "usuarios"
    __table_args__ = (SEM_REUSO,)
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[Optional[str]] = mapped_column(String(254), unique=True)
    senha_hash: Mapped[Optional[str]] = mapped_column(String(255))
    visitante: Mapped[bool] = mapped_column(Boolean, default=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime)
    expira_em: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True)


class Configuracao(Base):
    __tablename__ = "configuracao"
    __table_args__ = (PrimaryKeyConstraint("usuario_id", "chave"),)
    usuario_id: Mapped[int] = _dono()
    chave: Mapped[str] = mapped_column(String(60))
    valor: Mapped[str] = mapped_column(Text)


class Conta(Base):
    __tablename__ = "contas"
    __table_args__ = (CheckConstraint("length(trim(nome)) > 0", name="ck_contas_nome"),
                      UniqueConstraint("usuario_id", "externo_id", name="uq_contas_externo_id"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    nome: Mapped[str] = mapped_column(String(120))
    saldo_inicial_centavos: Mapped[int] = mapped_column(BigInteger, default=0)
    saldo_centavos: Mapped[int] = mapped_column(BigInteger, default=0)
    externo_id: Mapped[Optional[str]] = mapped_column(String(120))


class Cartao(Base):
    __tablename__ = "cartoes"
    __table_args__ = (
        CheckConstraint("length(trim(nome)) > 0", name="ck_cartoes_nome"),
        CheckConstraint("limite_total_centavos >= 0", name="ck_cartoes_limite"),
        CheckConstraint("fechamento BETWEEN 1 AND 31", name="ck_cartoes_fechamento"),
        CheckConstraint("vencimento BETWEEN 1 AND 31", name="ck_cartoes_vencimento"),
        UniqueConstraint("usuario_id", "externo_id", name="uq_cartoes_externo_id"),
        SEM_REUSO,
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    nome: Mapped[str] = mapped_column(String(120))
    limite_total_centavos: Mapped[int] = mapped_column(BigInteger)
    limite_usado_centavos: Mapped[int] = mapped_column(BigInteger, default=0)
    fechamento: Mapped[int] = mapped_column(Integer, default=10)
    vencimento: Mapped[int] = mapped_column(Integer, default=20)
    externo_id: Mapped[Optional[str]] = mapped_column(String(120))


class Categoria(Base):
    __tablename__ = "categorias"
    __table_args__ = (
        CheckConstraint("tipo IN ('income', 'expense')", name="ck_categorias_tipo"),
        CheckConstraint("limite_mensal_centavos >= 0", name="ck_categorias_limite"),
        PrimaryKeyConstraint("usuario_id", "chave"),
    )
    usuario_id: Mapped[int] = _dono()
    chave: Mapped[str] = mapped_column(String(60))
    nome: Mapped[str] = mapped_column(String(120))
    cor: Mapped[Optional[str]] = mapped_column(String(20))
    tipo: Mapped[str] = mapped_column(String(10))
    limite_mensal_centavos: Mapped[int] = mapped_column(BigInteger, default=0)
    ordem: Mapped[int] = mapped_column(Integer, default=0)


class Transacao(Base):
    __tablename__ = "transacoes"
    __table_args__ = (
        CheckConstraint("tipo IN ('income', 'expense')", name="ck_transacoes_tipo"),
        CheckConstraint("valor_centavos > 0", name="ck_transacoes_valor"),
        CheckConstraint("(conta_id IS NULL) <> (cartao_id IS NULL)", name="ck_transacoes_origem"),
        _categoria_de("transacoes"),
        UniqueConstraint("usuario_id", "externo_id", name="uq_transacoes_externo_id"),
        SEM_REUSO,
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    titulo: Mapped[str] = mapped_column(String(120))
    data: Mapped[date] = mapped_column(Date, index=True)
    categoria: Mapped[str] = mapped_column(String(60), index=True)
    tipo: Mapped[str] = mapped_column(String(10))
    valor_centavos: Mapped[int] = mapped_column(BigInteger)
    conta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("contas.id"), index=True)
    cartao_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cartoes.id"), index=True)
    externo_id: Mapped[Optional[str]] = mapped_column(String(120))


class Meta(Base):
    __tablename__ = "metas"
    __table_args__ = (
        CheckConstraint("valor_alvo_centavos > 0", name="ck_metas_alvo"),
        CheckConstraint("prioridade IN ('Alta', 'Média', 'Baixa')", name="ck_metas_prioridade"),
        _categoria_de("metas"),
        SEM_REUSO,
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    titulo: Mapped[str] = mapped_column(String(120))
    valor_alvo_centavos: Mapped[int] = mapped_column(BigInteger)
    categoria: Mapped[Optional[str]] = mapped_column(String(60))
    data_limite: Mapped[Optional[date]] = mapped_column(Date)
    prioridade: Mapped[str] = mapped_column(String(10), default="Média")
    aportes: Mapped[list["AporteMeta"]] = relationship(back_populates="meta", cascade="all, delete-orphan",
                                                     passive_deletes=True, order_by="(AporteMeta.data, AporteMeta.id)")


class AporteMeta(Base):
    __tablename__ = "aportes_meta"
    __table_args__ = (CheckConstraint("valor_centavos > 0", name="ck_aportes_valor"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    meta_id: Mapped[int] = mapped_column(ForeignKey("metas.id", ondelete="CASCADE"), index=True)
    conta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("contas.id", ondelete="SET NULL"))
    data: Mapped[date] = mapped_column(Date)
    valor_centavos: Mapped[int] = mapped_column(BigInteger)
    meta: Mapped[Meta] = relationship(back_populates="aportes")


class PagamentoFatura(Base):
    """(0003) Pagamento da fatura: sai da conta e libera o limite do cartão. Não é despesa: as compras já são."""
    __tablename__ = "pagamentos_fatura"
    __table_args__ = (CheckConstraint("valor_centavos > 0", name="ck_pagamentos_valor"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    cartao_id: Mapped[int] = mapped_column(ForeignKey("cartoes.id", ondelete="CASCADE"), index=True)
    conta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("contas.id", ondelete="SET NULL"))
    data: Mapped[date] = mapped_column(Date)
    valor_centavos: Mapped[int] = mapped_column(BigInteger)


class CompraPlanejada(Base):
    __tablename__ = "compras_planejadas"
    __table_args__ = (CheckConstraint("prioridade IN ('Alta', 'Média', 'Baixa')", name="ck_planejadas_prioridade"),
                      _categoria_de("compras_planejadas"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    nome: Mapped[str] = mapped_column(String(120))
    categoria: Mapped[Optional[str]] = mapped_column(String(60))
    valor_estimado_centavos: Mapped[Optional[int]] = mapped_column(BigInteger)
    data_desejada: Mapped[Optional[date]] = mapped_column(Date)
    prioridade: Mapped[str] = mapped_column(String(10), default="Média")
    comprado: Mapped[bool] = mapped_column(Boolean, default=False)


class CompraRapida(Base):
    __tablename__ = "compras_rapidas"
    __table_args__ = (CheckConstraint("quantidade > 0", name="ck_rapidas_quantidade"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    nome: Mapped[str] = mapped_column(String(120))
    quantidade: Mapped[int] = mapped_column(Integer, default=1)
    valor_real_centavos: Mapped[Optional[int]] = mapped_column(BigInteger)
    marcado: Mapped[bool] = mapped_column(Boolean, default=False)


class Sincronizacao(Base):
    __tablename__ = "sincronizacoes"
    __table_args__ = (SEM_REUSO,)
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = _dono()
    data_hora: Mapped[datetime] = mapped_column(DateTime)
    novas: Mapped[int] = mapped_column(Integer, default=0)
    avisos: Mapped[Optional[str]] = mapped_column(Text)


class TransacaoIgnorada(Base):
    __tablename__ = "transacoes_ignoradas"
    __table_args__ = (PrimaryKeyConstraint("usuario_id", "externo_id"),)
    usuario_id: Mapped[int] = _dono()
    externo_id: Mapped[str] = mapped_column(String(120))
