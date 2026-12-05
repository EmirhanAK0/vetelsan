"""Veritabanı bağlantısı (SQLite, WAL modu)."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from . import config


def _make_engine():
    eng = create_engine(
        f'sqlite:///{config.DB_PATH.as_posix()}',
        connect_args={'check_same_thread': False, 'timeout': 30},
    )

    @event.listens_for(eng, 'connect')
    def _pragmas(dbapi_conn, _record):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute('PRAGMA journal_mode=WAL')
        cur.execute('PRAGMA foreign_keys=ON')
        cur.execute('PRAGMA synchronous=NORMAL')
        cur.close()

    return eng


engine = _make_engine()


@contextmanager
def session() -> Iterator[Session]:
    """Kısa ömürlü oturum; nesneler commit sonrası da okunabilir kalır."""
    with Session(engine, expire_on_commit=False) as s:
        yield s


def create_tables() -> None:
    SQLModel.metadata.create_all(engine)


def checkpoint() -> None:
    """WAL içeriğini ana dosyaya yazar (yedekten önce)."""
    with engine.connect() as conn:
        conn.exec_driver_sql('PRAGMA wal_checkpoint(TRUNCATE)')
