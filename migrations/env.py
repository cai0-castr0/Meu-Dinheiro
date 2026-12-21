"""Ambiente do Alembic: usa a URL passada por api/migracoes.py ou a do .env/DATABASE_URL."""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from api.config import Config
from api.modelos import Base

cfg = context.config
if cfg.config_file_name and cfg.attributes.get("configure_logger", True):
    fileConfig(cfg.config_file_name)

url = cfg.get_main_option("sqlalchemy.url") or Config.do_ambiente().url_banco
target_metadata = Base.metadata


def rodar_offline():
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def rodar_online():
    if url.startswith("sqlite"):
        from pathlib import Path
        caminho = url.split("///", 1)[1] if "///" in url else ""
        if caminho and caminho != ":memory:":
            Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url)
    with engine.connect() as conexao:
        context.configure(connection=conexao, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    rodar_offline()
else:
    rodar_online()
