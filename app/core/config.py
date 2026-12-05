"""Uygulama yolları ve sabitler.

Veri klasörü varsayılan olarak proje kökündeki `data/` klasörüdür;
`VETELSAN_DATA` ortam değişkeniyle değiştirilebilir (testler bunu kullanır).
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

APP_NAME = 'Vetelsan İşletme Yönetimi'
APP_VERSION = '0.1.0'

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get('VETELSAN_DATA', ROOT_DIR / 'data')).resolve()
DB_PATH = DATA_DIR / 'vetelsan.db'
UPLOAD_DIR = DATA_DIR / 'dosyalar'
BACKUP_DIR = DATA_DIR / 'yedekler'
SECRET_FILE = DATA_DIR / '.oturum_anahtari'

HOST = os.environ.get('VETELSAN_HOST', '127.0.0.1')
PORT = int(os.environ.get('VETELSAN_PORT', '8765'))

for _d in (DATA_DIR, UPLOAD_DIR, BACKUP_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def storage_secret() -> str:
    """Tarayıcı oturumlarını imzalayan gizli anahtar; ilk çalıştırmada üretilir."""
    if not SECRET_FILE.exists():
        SECRET_FILE.write_text(secrets.token_urlsafe(48), encoding='utf-8')
    return SECRET_FILE.read_text(encoding='utf-8').strip()
