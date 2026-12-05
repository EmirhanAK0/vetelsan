r"""Veritabanı şema göçleri (Alembic).

Uygulama açılışında `upgrade()` çağrılır. Yeni bir modül tablo eklediğinde veya tablo değiştiğinde:

    .venv\Scripts\python.exe -m app.core.migrate yeni "stok tablolari"

komutu değişikliği algılayıp `app/migrations/versions/` altına yeni göç dosyası yazar.
"""
from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from . import config, db

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / 'migrations'
BASELINE = '0001'  # 1. aşamadaki çekirdek tablolar


def _config() -> Config:
    cfg = Config()
    cfg.set_main_option('script_location', MIGRATIONS_DIR.as_posix())
    cfg.set_main_option('sqlalchemy.url', f'sqlite:///{config.DB_PATH.as_posix()}')
    return cfg


def upgrade() -> None:
    cfg = _config()
    tables = set(inspect(db.engine).get_table_names())
    if 'kullanici' in tables and 'alembic_version' not in tables:
        # Göç sistemi gelmeden önce oluşturulmuş veritabanı: çekirdek şemayı kabul et
        command.stamp(cfg, BASELINE)
    command.upgrade(cfg, 'head')


def new_revision(message: str) -> None:
    from .bootstrap import load_definitions
    load_definitions()
    revs = sorted(p.name[:4] for p in (MIGRATIONS_DIR / 'versions').glob('[0-9][0-9][0-9][0-9]_*.py'))
    next_id = f'{int(revs[-1]) + 1:04d}' if revs else BASELINE
    command.revision(_config(), message=message, autogenerate=True, rev_id=next_id)


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'yeni':
        upgrade()
        new_revision(' '.join(sys.argv[2:]))
    else:
        print('Kullanım: python -m app.core.migrate yeni "açıklama"')
