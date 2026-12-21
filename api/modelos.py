"""Tabelas da v2 (SQLAlchemy 2, estilo Mapped). A migração inicial do Alembic
(migrations/versions/0001_esquema_inicial.py) cria exatamente isto.

Diferenças para a v1 (backend/esquema.sql):
- todo valor em dinheiro é inteiro em centavos (coluna *_centavos, BIGINT: até R$ 1 bilhão cabe folgado);
- contas têm saldo_inicial_centavos; saldo_centavos = inicial + efeito das transações e aportes;
- metas não guardam valor_atual: ele é sempre a soma dos aportes (item 12);
- datas são DATE de verdade (no SQLite viram texto ISO, no PostgreSQL o tipo date).
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# Como o AUTOINCREMENT da v1: o SQLite nunca reaproveita o id de um registro apagado
# (no PostgreSQL as sequências já funcionam assim).
SEM_REUSO = {"sqlite_autoincrement": True}


class Configuracao(Base):
    __tablename__ = "configuracao"
    chave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[str] = mapped_column(Text)


class Conta(Base):
    __tablename__ = "contas"
    __table_args__ = (CheckConstraint("length(trim(nome)) > 0", name="ck_contas_nome"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    saldo_inicial_centavos: Mapped[int] = mapped_column(BigInteger, default=0)
    saldo_centavos: Mapped[int] = mapped_column(BigInteger, default=0)
    externo_id: Mapped[Optional[str]] = mapped_column(String(120), unique=True)


class Cartao(Base):
    __tablename__ = "cartoes"
    __table_args__ = (
        CheckConstraint("length(trim(nome)) > 0", name="ck_cartoes_nome"),
        CheckConstraint("limite_total_centavos >= 0", name="ck_cartoes_limite"),
        CheckConstraint("fechamento BETWEEN 1 AND 31", name="ck_cartoes_fechamento"),
        CheckConstraint("vencimento BETWEEN 1 AND 31", name="ck_cartoes_vencimento"),
        SEM_REUSO,
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    limite_total_centavos: Mapped[int] = mapped_column(BigInteger)
    limite_usado_centavos: Mapped[int] = mapped_column(BigInteger, default=0)
    fechamento: Mapped[int] = mapped_column(Integer, default=10)
    vencimento: Mapped[int] = mapped_column(Integer, default=20)
    externo_id: Mapped[Optional[str]] = mapped_column(String(120), unique=True)


class Categoria(Base):
    __tablename__ = "categorias"
    __table_args__ = (
        CheckConstraint("tipo IN ('income', 'expense')", name="ck_categorias_tipo"),
        CheckConstraint("limite_mensal_centavos >= 0", name="ck_categorias_limite"),
    )
    chave: Mapped[str] = mapped_column(String(60), primary_key=True)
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
        SEM_REUSO,
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(120))
    data: Mapped[date] = mapped_column(Date, index=True)
    categoria: Mapped[str] = mapped_column(ForeignKey("categorias.chave"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))
    valor_centavos: Mapped[int] = mapped_column(BigInteger)
    conta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("contas.id"), index=True)
    cartao_id: Mapped[Optional[int]] = mapped_column(ForeignKey("cartoes.id"), index=True)
    externo_id: Mapped[Optional[str]] = mapped_column(String(120), unique=True)


class Meta(Base):
    __tablename__ = "metas"
    __table_args__ = (
        CheckConstraint("valor_alvo_centavos > 0", name="ck_metas_alvo"),
        CheckConstraint("prioridade IN ('Alta', 'Média', 'Baixa')", name="ck_metas_prioridade"),
        SEM_REUSO,
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str] = mapped_column(String(120))
    valor_alvo_centavos: Mapped[int] = mapped_column(BigInteger)
    categoria: Mapped[Optional[str]] = mapped_column(ForeignKey("categorias.chave"))
    data_limite: Mapped[Optional[date]] = mapped_column(Date)
    prioridade: Mapped[str] = mapped_column(String(10), default="Média")
    aportes: Mapped[list["AporteMeta"]] = relationship(back_populates="meta", cascade="all, delete-orphan",
                                                     passive_deletes=True, order_by="(AporteMeta.data, AporteMeta.id)")


class AporteMeta(Base):
    __tablename__ = "aportes_meta"
    __table_args__ = (CheckConstraint("valor_centavos > 0", name="ck_aportes_valor"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    meta_id: Mapped[int] = mapped_column(ForeignKey("metas.id", ondelete="CASCADE"), index=True)
    conta_id: Mapped[Optional[int]] = mapped_column(ForeignKey("contas.id", ondelete="SET NULL"))
    data: Mapped[date] = mapped_column(Date)
    valor_centavos: Mapped[int] = mapped_column(BigInteger)
    meta: Mapped[Meta] = relationship(back_populates="aportes")


class CompraPlanejada(Base):
    __tablename__ = "compras_planejadas"
    __table_args__ = (CheckConstraint("prioridade IN ('Alta', 'Média', 'Baixa')", name="ck_planejadas_prioridade"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    categoria: Mapped[Optional[str]] = mapped_column(ForeignKey("categorias.chave"))
    valor_estimado_centavos: Mapped[Optional[int]] = mapped_column(BigInteger)
    data_desejada: Mapped[Optional[date]] = mapped_column(Date)
    prioridade: Mapped[str] = mapped_column(String(10), default="Média")
    comprado: Mapped[bool] = mapped_column(Boolean, default=False)


class CompraRapida(Base):
    __tablename__ = "compras_rapidas"
    __table_args__ = (CheckConstraint("quantidade > 0", name="ck_rapidas_quantidade"), SEM_REUSO)
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    quantidade: Mapped[int] = mapped_column(Integer, default=1)
    valor_real_centavos: Mapped[Optional[int]] = mapped_column(BigInteger)
    marcado: Mapped[bool] = mapped_column(Boolean, default=False)


class Sincronizacao(Base):
    __tablename__ = "sincronizacoes"
    __table_args__ = (SEM_REUSO,)
    id: Mapped[int] = mapped_column(primary_key=True)
    data_hora: Mapped[datetime] = mapped_column(DateTime)
    novas: Mapped[int] = mapped_column(Integer, default=0)
    avisos: Mapped[Optional[str]] = mapped_column(Text)


class TransacaoIgnorada(Base):
    __tablename__ = "transacoes_ignoradas"
    externo_id: Mapped[str] = mapped_column(String(120), primary_key=True)
