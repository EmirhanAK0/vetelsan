"""Denetim günlüğü: kim, ne zaman, neyi değiştirdi."""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any

from sqlalchemy import inspect as sa_inspect
from sqlmodel import SQLModel, col, select

from .db import session
from .models import AuditLog

_HIDDEN_FIELDS = {'password_hash'}


def _jsonable(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def log(action: str, *, user: Any = None, entity: str = '', entity_id: Any = '',
        summary: str = '', changes: dict | None = None) -> None:
    entry = AuditLog(
        user_id=getattr(user, 'id', None),
        username=getattr(user, 'username', '') or '',
        action=action,
        entity=entity,
        entity_id=str(entity_id or ''),
        summary=summary,
        changes=json.dumps({k: [_jsonable(a), _jsonable(b)] for k, (a, b) in (changes or {}).items()},
                           ensure_ascii=False) if changes else '',
    )
    with session() as s:
        s.add(entry)
        s.commit()


def diff(obj: SQLModel) -> dict[str, tuple[Any, Any]]:
    """Oturumda değiştirilmiş (henüz commit edilmemiş) nesnenin alan farkları."""
    result: dict[str, tuple[Any, Any]] = {}
    state = sa_inspect(obj)
    for attr in state.attrs:
        if attr.key in _HIDDEN_FIELDS:
            continue
        hist = attr.history
        if hist.has_changes():
            old = hist.deleted[0] if hist.deleted else None
            new = hist.added[0] if hist.added else None
            result[attr.key] = (old, new)
    return result


def recent(limit: int = 200, entity: str | None = None, action: str | None = None,
           text: str | None = None, entity_id: object | None = None) -> list[AuditLog]:
    with session() as s:
        q = select(AuditLog).order_by(col(AuditLog.at).desc(), col(AuditLog.id).desc())
        if entity:
            q = q.where(AuditLog.entity == entity)
        if entity_id is not None:
            q = q.where(AuditLog.entity_id == str(entity_id))
        if action:
            q = q.where(AuditLog.action == action)
        if text:
            like = f'%{text}%'
            q = q.where(col(AuditLog.summary).like(like) | col(AuditLog.username).like(like))
        return list(s.exec(q.limit(limit)))
