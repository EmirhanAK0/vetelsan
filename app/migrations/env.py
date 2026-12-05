"""Alembic ortamı: tüm modüllerin tablolarını SQLModel.metadata üzerinden görür."""
from alembic import context
from sqlmodel import SQLModel

from app.core import db
from app.core.bootstrap import load_definitions

load_definitions()
target_metadata = SQLModel.metadata


def run_migrations_online() -> None:
    with db.engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata,
                          render_as_batch=True, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
