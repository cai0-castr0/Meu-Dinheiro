/* ================= esquema SQL (DDL) simulado + dump ================= */
const SQL_SCHEMA = `-- Meu Dinheiro — esquema simulado em memória / localStorage (aplicação completa)
CREATE TABLE contas (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  saldo REAL NOT NULL DEFAULT 0
);

CREATE TABLE cartoes (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  limiteTotal REAL NOT NULL,
  limiteUsado REAL NOT NULL DEFAULT 0,
  fechamento INTEGER,
  vencimento INTEGER
);

CREATE TABLE categorias (
  key TEXT PRIMARY KEY,
  label TEXT NOT NULL,
  color TEXT,
  limiteMensal REAL NOT NULL DEFAULT 0
);

CREATE TABLE transacoes (
  id INTEGER PRIMARY KEY,
  titulo TEXT NOT NULL,
  data TEXT NOT NULL,
  categoria TEXT NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('income','expense')),
  valor REAL NOT NULL,
  origemTipo TEXT NOT NULL CHECK (origemTipo IN ('conta','cartao')),
  origemId INTEGER NOT NULL
);

CREATE TABLE metas (
  id INTEGER PRIMARY KEY,
  titulo TEXT NOT NULL,
  valorAlvo REAL NOT NULL,
  valorAtual REAL NOT NULL DEFAULT 0,
  categoria TEXT,
  dataLimite TEXT,
  prioridade TEXT
);

CREATE TABLE aportes_meta (
  metaId INTEGER NOT NULL REFERENCES metas(id),
  data TEXT NOT NULL,
  valor REAL NOT NULL
);

CREATE TABLE compras_planejadas (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  categoria TEXT,
  valorEstimado REAL,
  dataDesejada TEXT,
  prioridade TEXT,
  comprado INTEGER DEFAULT 0
);

CREATE TABLE compras_rapidas (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  quantidade INTEGER DEFAULT 1,
  valorReal REAL,
  marcado INTEGER DEFAULT 0
);
`;
function sqlValue(v) {
  if (v === null || v === undefined) return "NULL";
  if (typeof v === "number") return v;
  if (typeof v === "boolean") return v ? 1 : 0;
  if (Array.isArray(v) || typeof v === "object") return "NULL";
  return "'" + String(v).replace(/'/g, "''") + "'";
}
function insertsFor(table, rows, excludeKeys) {
  excludeKeys = excludeKeys || [];
  return rows.map((row) => {
    const keys = Object.keys(row).filter((k) => excludeKeys.indexOf(k) === -1);
    return `INSERT INTO ${table} (${keys.join(",")}) VALUES (${keys.map((k) => sqlValue(row[k])).join(",")});`;
  }).join("\n");
}
function buildSqlDump(s) {
  let out = SQL_SCHEMA + "\n";
  out += insertsFor("contas", s.contas) + "\n\n";
  out += insertsFor("cartoes", s.cartoes) + "\n\n";
  out += insertsFor("categorias", s.categorias) + "\n\n";
  out += insertsFor("transacoes", s.transacoes) + "\n\n";
  out += insertsFor("metas", s.metas, ["aportes"]) + "\n\n";
  s.metas.forEach((m) => {
    if (m.aportes && m.aportes.length) out += insertsFor("aportes_meta", m.aportes.map((a) => ({ metaId: m.id, ...a }))) + "\n";
  });
  out += "\n" + insertsFor("compras_planejadas", s.comprasPlanejadas) + "\n\n";
  out += insertsFor("compras_rapidas", s.comprasRapidas) + "\n";
  return out;
}
