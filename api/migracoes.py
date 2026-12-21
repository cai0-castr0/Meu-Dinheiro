"""Roda as migrações do Alembic por código (o servidor chama ao subir)."""
from pathlib import Path

from alembic import command
from alembic.config import Config as ConfigAlembic

RAIZ = Path(__file__).resolve().parent.parent


def config_alembic(url):
    cfg = ConfigAlembic(str(RAIZ / "alembic.ini"))
    cfg.set_main_option("script_location", str(RAIZ / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    return cfg


def atualizar(url, revisao="head"):
    command.upgrade(config_alembic(url), revisao)


def voltar(url, revisao="base"):
    command.downgrade(config_alembic(url), revisao)
