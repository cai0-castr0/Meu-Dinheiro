"""Meu Dinheiro, API v2: FastAPI + SQLAlchemy 2 + Alembic.

Mantém o contrato /api/* da v1 (backend/), então o mesmo front-end funciona com as
duas. O que muda por dentro: dinheiro em centavos inteiros, saldo inicial separado
das transações, valor guardado das metas calculado pelos aportes, validação com
Pydantic, SQLite (uso pessoal) ou PostgreSQL pela mesma camada.
"""
