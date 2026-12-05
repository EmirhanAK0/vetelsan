"""Çekirdek veri tabloları: kullanıcı, rol, ayar, denetim günlüğü, tanımlar, dosya ekleri."""
from __future__ import annotations

import json
from datetime import datetime

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel


def simdi() -> datetime:
    return datetime.now().replace(microsecond=0)


class Role(SQLModel, table=True):
    __tablename__ = 'rol'

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)
    description: str = ''
    permissions: str = '[]'  # JSON liste; '*' tüm yetkiler
    is_system: bool = False  # Yönetici rolü silinemez

    def perm_list(self) -> list[str]:
        return json.loads(self.permissions or '[]')

    def set_perms(self, perms: list[str]) -> None:
        self.permissions = json.dumps(sorted(set(perms)), ensure_ascii=False)


class User(SQLModel, table=True):
    __tablename__ = 'kullanici'

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(unique=True, index=True)
    full_name: str = ''
    password_hash: str
    role_id: int = Field(foreign_key='rol.id')
    active: bool = True
    created_at: NaiveDatetime = Field(default_factory=simdi)
    last_login: NaiveDatetime | None = None


class Setting(SQLModel, table=True):
    __tablename__ = 'ayar'

    key: str = Field(primary_key=True)
    value: str = 'null'  # JSON


class AuditLog(SQLModel, table=True):
    __tablename__ = 'denetim_gunlugu'

    id: int | None = Field(default=None, primary_key=True)
    at: NaiveDatetime = Field(default_factory=simdi, index=True)
    user_id: int | None = None
    username: str = ''
    action: str = Field(index=True)  # ekle, duzenle, sil, giris, cikis, yedek, ...
    entity: str = Field(default='', index=True)
    entity_id: str = ''
    summary: str = ''
    changes: str = ''  # JSON {alan: [eski, yeni]}


class Definition(SQLModel, table=True):
    """Ortak tanımlar: birim, KDV oranı, etiket vb. (kind ile ayrılır)."""
    __tablename__ = 'tanim'

    id: int | None = Field(default=None, primary_key=True)
    kind: str = Field(index=True)
    name: str
    value: float | None = None
    sort: int = 0
    active: bool = True


class Attachment(SQLModel, table=True):
    """Herhangi bir kayda bağlanan dosya."""
    __tablename__ = 'dosya_eki'

    id: int | None = Field(default=None, primary_key=True)
    entity: str = Field(index=True)
    entity_id: str = Field(index=True)
    filename: str
    stored_path: str  # UPLOAD_DIR'e göre göreli yol
    size: int = 0
    sha256: str = Field(default='', index=True)
    note: str = ''
    uploaded_by: str = ''
    uploaded_at: NaiveDatetime = Field(default_factory=simdi)
