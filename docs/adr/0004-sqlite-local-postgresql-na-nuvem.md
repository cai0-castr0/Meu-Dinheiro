# 0004. SQLite no uso pessoal, PostgreSQL no servidor

**Situação:** aceita (Fases 4 e 5B)

## Contexto
O uso pessoal roda num computador só, com um usuário, sem Docker e sem internet obrigatória.
Já a versão com login (`MODO=demo`) é multiusuário e pode ser hospedada, onde o disco do
servidor é efêmero e vários processos podem gravar ao mesmo tempo.

## Decisão
- **Uso pessoal:** SQLite num arquivo (`dados/meu-dinheiro.db`), com WAL e gravações em fila
  (`BEGIN IMMEDIATE`). Backup é copiar um arquivo; nada para instalar.
- **Servidor e Docker:** PostgreSQL 16 (`DATABASE_URL`), que o `docker compose` sobe junto.
  Se um dia for hospedado, o banco fica num PostgreSQL gerenciado gratuito (Neon), nunca no
  disco do servidor.

O código é o mesmo: SQLAlchemy e Alembic escondem a diferença, e a migração 0002 (usuário em
cada linha) foi escrita para os dois.

## Consequências
- A suíte roda nos dois bancos (`MD_TESTE_POSTGRES`), e o CI testa os dois a cada push.
- Só entra SQL que os dois bancos aceitam; o que é do SQLite (`PRAGMA`, WAL) fica isolado em
  `api/db.py` e na leitura do banco da v1 (`api/migracao_v1.py`).
- O Analytics segue a mesma ideia: warehouse em PostgreSQL no `docker compose`, e Parquet/DuckDB
  na versão publicada.
