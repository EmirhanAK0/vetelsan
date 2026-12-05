"""Yedekleme ve geri yükleme: veritabanı + yüklenen dosyalar tek bir zip içinde."""
from __future__ import annotations

import shutil
import sqlite3
import tempfile
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import audit, config, db, settings

_DB_NAME = 'vetelsan.db'
_FILES_PREFIX = 'dosyalar/'


@dataclass
class BackupInfo:
    path: Path
    created: datetime
    size: int
    reason: str


def _safe_reason(reason: str) -> str:
    keep = ''.join(c if c.isalnum() else '-' for c in reason.lower())
    return '-'.join(p for p in keep.split('-') if p)[:30] or 'elle'


def create_backup(reason: str = 'elle', user=None) -> Path:  # noqa: ANN001
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    target = config.BACKUP_DIR / f'yedek_{stamp}_{_safe_reason(reason)}.zip'
    db.checkpoint()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = Path(tmp) / _DB_NAME
        src = sqlite3.connect(config.DB_PATH)
        dst = sqlite3.connect(tmp_db)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
        with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.write(tmp_db, _DB_NAME)
            for f in config.UPLOAD_DIR.rglob('*'):
                if f.is_file():
                    zf.write(f, _FILES_PREFIX + f.relative_to(config.UPLOAD_DIR).as_posix())
    audit.log('yedek', user=user, entity='sistem', entity_id=target.name, summary=f'Yedek alındı ({reason})')
    prune()
    return target


def list_backups() -> list[BackupInfo]:
    items = []
    for p in config.BACKUP_DIR.glob('yedek_*.zip'):
        parts = p.stem.split('_', 3)
        try:
            created = datetime.strptime(f'{parts[1]}_{parts[2]}', '%Y%m%d_%H%M%S')
        except (IndexError, ValueError):
            created = datetime.fromtimestamp(p.stat().st_mtime)
        reason = parts[3].replace('-', ' ') if len(parts) > 3 else ''
        items.append(BackupInfo(p, created, p.stat().st_size, reason))
    return sorted(items, key=lambda b: b.created, reverse=True)


def prune() -> None:
    keep = max(int(settings.get('sistem.yedek_sayisi') or 14), 1)
    for info in list_backups()[keep:]:
        info.path.unlink(missing_ok=True)


def last_backup_age_hours() -> float | None:
    items = list_backups()
    if not items:
        return None
    return (datetime.now() - items[0].created).total_seconds() / 3600


def auto_backup_if_due() -> Path | None:
    if not settings.get('sistem.otomatik_yedek'):
        return None
    age = last_backup_age_hours()
    if age is None or age >= 24:
        return create_backup('otomatik')
    return None


def restore(backup_path: Path, user=None) -> None:  # noqa: ANN001
    """Yedeği geri yükler. Önce mevcut durumun yedeği alınır."""
    with zipfile.ZipFile(backup_path) as zf:
        if _DB_NAME not in zf.namelist():
            raise ValueError('Bu dosya geçerli bir yedek değil.')
    with tempfile.TemporaryDirectory() as tmp:
        # Güvenlik yedeği eski yedekleri temizleyebileceği için önce kopyasını al
        work_copy = Path(tmp) / 'geri_yukle.zip'
        shutil.copy2(backup_path, work_copy)
        create_backup('geri yukleme oncesi', user=user)
        _restore_from(work_copy)
    audit.log('geri_yukle', user=user, entity='sistem', entity_id=backup_path.name,
              summary=f'Yedek geri yüklendi: {backup_path.name}')


def _restore_from(zip_path: Path) -> None:
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        db.engine.dispose()
        for suffix in ('-wal', '-shm'):
            Path(str(config.DB_PATH) + suffix).unlink(missing_ok=True)
        with zf.open(_DB_NAME) as src, open(config.DB_PATH, 'wb') as dst:
            shutil.copyfileobj(src, dst)
        if config.UPLOAD_DIR.exists():
            old = config.UPLOAD_DIR.with_name(f'dosyalar_eski_{int(time.time())}')
            config.UPLOAD_DIR.rename(old)
            shutil.rmtree(old, ignore_errors=True)
        config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        root = config.UPLOAD_DIR.resolve()
        for name in names:
            if not name.startswith(_FILES_PREFIX) or name.endswith('/'):
                continue
            dest = (config.UPLOAD_DIR / name[len(_FILES_PREFIX):]).resolve()
            if root not in dest.parents:  # zip içinden klasör dışına yazmayı engelle
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(name) as src, open(dest, 'wb') as dst:
                shutil.copyfileobj(src, dst)
