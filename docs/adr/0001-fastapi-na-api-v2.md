# 0001. FastAPI + SQLAlchemy + Alembic na API v2

**Situação:** aceita (Fase 4)

## Contexto
A v1 é um servidor da biblioteca padrão do Python (`http.server` + `sqlite3`), sem nenhuma
dependência. Funciona bem para uso pessoal, mas cada validação é escrita à mão, não há
documentação da API, trocar de banco exige reescrever o SQL e mudanças de esquema não têm
histórico. O teste de estresse achou 23 problemas, vários deles de validação e de concorrência.

## Decisão
Escrever a API v2 com **FastAPI** (rotas e documentação OpenAPI em `/docs`), **Pydantic 2**
(validação declarativa dos corpos), **SQLAlchemy 2** (mesmo código para SQLite e PostgreSQL)
e **Alembic** (migrações versionadas, reversíveis e testadas). A v2 atende o mesmo front e as
mesmas rotas da v1; a v1 continua funcionando para o uso pessoal até a troca ser aprovada.

## Consequências
- A mesma suíte de testes roda contra as duas versões (`[v1]` e `[v2]`), e um teste de paridade
  manda 3.000 pedidos aleatórios para as duas e compara respostas e estado.
- A v2 precisa de `pip install`; a v1 continua sem dependências.
- Migrações (`migrations/`) são o único jeito de mudar o esquema; cada uma tem `downgrade` e
  teste de ida e volta num banco sintético, inclusive no PostgreSQL.
- Alternativas descartadas: Flask (validação e documentação manuais de novo) e Django (pesado
  demais para uma API de um usuário).
