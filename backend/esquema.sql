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
  saldo REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS cartoes (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  nome         TEXT NOT NULL CHECK (length(trim(nome)) > 0),
  limite_total REAL NOT NULL CHECK (limite_total >= 0),
  limite_usado REAL NOT NULL DEFAULT 0,
  fechamento   INTEGER NOT NULL DEFAULT 10 CHECK (fechamento BETWEEN 1 AND 31),
  vencimento   INTEGER NOT NULL DEFAULT 20 CHECK (vencimento BETWEEN 1 AND 31)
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
