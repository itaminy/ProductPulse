import os

from alembic import context
from sqlalchemy import create_engine, make_url, pool

from database.models import Base


def database_url():
    value = os.environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("Set DATABASE_URL to a postgresql+psycopg connection URL.")
    url = make_url(value)
    if url.drivername != "postgresql+psycopg":
        raise RuntimeError("Migrations require PostgreSQL with the psycopg driver.")
    return url


def run_migrations():
    url = database_url()
    if context.is_offline_mode():
        context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_engine(url, poolclass=pool.NullPool, connect_args={"options": "-c timezone=UTC"})
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


run_migrations()
