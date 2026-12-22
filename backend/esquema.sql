-- Meu Dinheiro — esquema do banco SQLite (arquivo dados/meu-dinheiro.db)
-- Executado pelo backend/banco.py na primeira vez que o servidor sobe.
-- Valores em dinheiro ficam em REAL arredondado a 2 casas; datas em TEXT no formato ISO (AAAA-MM-DD).

PRAGMA foreign_keys = ON;

-- Controle interno do banco (versão do esquema, migração do localStorage etc.)
CREATE TABLE IF NOT EXISTS configuracao (
  chave TEXT PRIMARY KEY,
  valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contas (
  id    INTEGER PRIMARY KEY AUTOINCREMENT,
  nome  TEXT NOT NULL CHECK (length(trim(nome)) > 0),
  saldo REAL NOT NULL DEFAULT 0,
  -- id da conta na Pluggy quando ela vem da sincronização com o banco (NULL = conta manual)
  externo_id TEXT
);

CREATE TABLE IF NOT EXISTS cartoes (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  nome         TEXT NOT NULL CHECK (length(trim(nome)) > 0),
  limite_total REAL NOT NULL CHECK (limite_total >= 0),
  limite_usado REAL NOT NULL DEFAULT 0,
  fechamento   INTEGER NOT NULL DEFAULT 10 CHECK (fechamento BETWEEN 1 AND 31),
  vencimento   INTEGER NOT NULL DEFAULT 20 CHECK (vencimento BETWEEN 1 AND 31),
  externo_id   TEXT -- id do cartão na Pluggy (NULL = cartão manual)
);

-- Categorias de despesa (com limite mensal do orçamento) e de receita (limite 0).
CREATE TABLE IF NOT EXISTS categorias (
  chave         TEXT PRIMARY KEY,
  nome          TEXT NOT NULL,
  cor           TEXT,
  tipo          TEXT NOT NULL CHECK (tipo IN ('income', 'expense')),
  limite_mensal REAL NOT NULL DEFAULT 0 CHECK (limite_mensal >= 0)
);

-- Cada transação sai de UMA conta ou de UM cartão (nunca dos dois, nunca de nenhum).
CREATE TABLE IF NOT EXISTS transacoes (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  titulo    TEXT NOT NULL,
  data      TEXT NOT NULL,
  categoria TEXT NOT NULL REFERENCES categorias(chave),
  tipo      TEXT NOT NULL CHECK (tipo IN ('income', 'expense')),
  valor     REAL NOT NULL CHECK (valor > 0),
  conta_id  INTEGER REFERENCES contas(id),
  cartao_id INTEGER REFERENCES cartoes(id),
  -- id da transação na Pluggy (NULL = lançada à mão). Transação com externo_id
  -- não mexe no saldo: o saldo das contas sincronizadas vem do próprio banco.
  externo_id TEXT,
  CHECK ((conta_id IS NULL) <> (cartao_id IS NULL))
);
CREATE INDEX IF NOT EXISTS idx_transacoes_data      ON transacoes(data);
CREATE INDEX IF NOT EXISTS idx_transacoes_categoria ON transacoes(categoria);
CREATE INDEX IF NOT EXISTS idx_transacoes_conta     ON transacoes(conta_id);
CREATE INDEX IF NOT EXISTS idx_transacoes_cartao    ON transacoes(cartao_id);

CREATE TABLE IF NOT EXISTS metas (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  titulo      TEXT NOT NULL,
  valor_alvo  REAL NOT NULL CHECK (valor_alvo > 0),
  valor_atual REAL NOT NULL DEFAULT 0 CHECK (valor_atual >= 0),
  categoria   TEXT REFERENCES categorias(chave),
  data_limite TEXT,
  prioridade  TEXT CHECK (prioridade IN ('Alta', 'Média', 'Baixa'))
);

-- Histórico de aportes. Apagar a meta apaga os aportes; apagar a conta só esquece de onde veio.
CREATE TABLE IF NOT EXISTS aportes_meta (
  id       INTEGER PRIMARY KEY AUTOINCREMENT,
  meta_id  INTEGER NOT NULL REFERENCES metas(id) ON DELETE CASCADE,
  conta_id INTEGER REFERENCES contas(id) ON DELETE SET NULL,
  data     TEXT NOT NULL,
  valor    REAL NOT NULL CHECK (valor > 0)
);
CREATE INDEX IF NOT EXISTS idx_aportes_meta ON aportes_meta(meta_id);

-- Pagamentos de fatura: o dinheiro sai da conta e o limite usado do cartão diminui.
-- Não é uma transação: cada compra já conta como despesa no dia em que foi feita.
-- Apagar o cartão apaga os pagamentos dele; apagar a conta só esquece de onde saiu.
CREATE TABLE IF NOT EXISTS pagamentos_fatura (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  cartao_id INTEGER NOT NULL REFERENCES cartoes(id) ON DELETE CASCADE,
  conta_id  INTEGER REFERENCES contas(id) ON DELETE SET NULL,
  data      TEXT NOT NULL,
  valor     REAL NOT NULL CHECK (valor > 0)
);
CREATE INDEX IF NOT EXISTS idx_pagamentos_cartao ON pagamentos_fatura(cartao_id);

CREATE TABLE IF NOT EXISTS compras_planejadas (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  nome           TEXT NOT NULL,
  categoria      TEXT REFERENCES categorias(chave),
  valor_estimado REAL,
  data_desejada  TEXT,
  prioridade     TEXT CHECK (prioridade IN ('Alta', 'Média', 'Baixa')),
  comprado       INTEGER NOT NULL DEFAULT 0 CHECK (comprado IN (0, 1))
);

CREATE TABLE IF NOT EXISTS compras_rapidas (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  nome       TEXT NOT NULL,
  quantidade INTEGER NOT NULL DEFAULT 1 CHECK (quantidade > 0),
  valor_real REAL,
  marcado    INTEGER NOT NULL DEFAULT 0 CHECK (marcado IN (0, 1))
);

-- Sincronização com os bancos (Pluggy / Open Finance). Os índices únicos de
-- externo_id ficam em banco.py, porque bancos antigos ganham a coluna por ALTER TABLE.

-- Uma linha por sincronização que deu certo (o que entrou e os avisos).
CREATE TABLE IF NOT EXISTS sincronizacoes (
  id        INTEGER PRIMARY KEY AUTOINCREMENT,
  data_hora TEXT NOT NULL,           -- AAAA-MM-DD HH:MM:SS, hora local
  novas     INTEGER NOT NULL DEFAULT 0,
  avisos    TEXT                     -- texto livre, uma linha por aviso
);

-- Transações do banco que a pessoa apagou: a próxima sincronização não traz de volta.
CREATE TABLE IF NOT EXISTS transacoes_ignoradas (
  externo_id TEXT PRIMARY KEY
);
