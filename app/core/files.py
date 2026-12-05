"""Kayıtlara dosya ekleme altyapısı. Dosyalar veritabanında değil `data/dosyalar/` altında tutulur."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from pathlib import Path

from sqlmodel import col, select

from . import audit, config
from .db import session
from .models import Attachment

_BAD_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def clean_filename(name: str) -> str:
    name = _BAD_CHARS.sub('_', Path(name).name).strip(' .')
    return name[:150] or 'dosya'


def save_bytes(data: bytes, filename: str, subdir: str) -> tuple[str, str]:
    """Dosyayı kaydeder; (göreli yol, sha256) döndürür."""
    digest = hashlib.sha256(data).hexdigest()
    folder = config.UPLOAD_DIR / subdir / datetime.now().strftime('%Y-%m')
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'{digest[:10]}_{clean_filename(filename)}'
    target.write_bytes(data)
    return target.relative_to(config.UPLOAD_DIR).as_posix(), digest


def absolute(stored_path: str) -> Path:
    path = (config.UPLOAD_DIR / stored_path).resolve()
    if config.UPLOAD_DIR.resolve() not in path.parents:
        raise ValueError('Geçersiz dosya yolu')
    return path


def attach(entity: str, entity_id: object, filename: str, data: bytes, user=None,  # noqa: ANN001
           note: str = '') -> Attachment:
    rel, digest = save_bytes(data, filename, entity)
    att = Attachment(entity=entity, entity_id=str(entity_id), filename=clean_filename(filename),
                     stored_path=rel, size=len(data), sha256=digest, note=note,
                     uploaded_by=getattr(user, 'username', ''))
    with session() as s:
        s.add(att)
        s.commit()
        s.refresh(att)
    audit.log('ekle', user=user, entity=entity, entity_id=entity_id, summary=f'Dosya eklendi: {att.filename}')
    return att


def list_for(entity: str, entity_id: object) -> list[Attachment]:
    with session() as s:
        q = select(Attachment).where(Attachment.entity == entity, Attachment.entity_id == str(entity_id))
        return list(s.exec(q.order_by(col(Attachment.uploaded_at).desc())))


def find_by_hash(digest: str) -> Attachment | None:
    with session() as s:
        return s.exec(select(Attachment).where(Attachment.sha256 == digest)).first()


def delete(att_id: int, user=None) -> None:  # noqa: ANN001
    with session() as s:
        att = s.get(Attachment, att_id)
        if att is None:
            return
        s.delete(att)
        s.commit()
    try:
        absolute(att.stored_path).unlink(missing_ok=True)
    except ValueError:
        pass
    audit.log('sil', user=user, entity=att.entity, entity_id=att.entity_id, summary=f'Dosya silindi: {att.filename}')
