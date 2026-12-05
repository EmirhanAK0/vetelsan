"""Kullanıcı ve rol yönetimi iş kuralları (arayüzden bağımsız)."""
from __future__ import annotations

from sqlmodel import func, select

from . import audit
from .db import session
from .models import Role, User
from .permissions import CurrentUser


def list_users() -> list[tuple[User, Role]]:
    with session() as s:
        return list(s.exec(select(User, Role).join(Role).order_by(User.username)))


def list_roles() -> list[Role]:
    with session() as s:
        return list(s.exec(select(Role).order_by(Role.is_system.desc(), Role.name)))


def _active_admin_count(s) -> int:  # noqa: ANN001
    return s.exec(select(func.count()).select_from(User).join(Role)
                  .where(User.active == True, Role.is_system == True)).one()  # noqa: E712


def update_user(user_id: int, *, full_name: str, role_id: int, active: bool, by: CurrentUser) -> None:
    with session() as s:
        user = s.get(User, user_id)
        if user is None:
            raise ValueError('Kullanıcı bulunamadı.')
        user.full_name = full_name.strip()
        user.role_id = role_id
        user.active = active
        changes = audit.diff(user)
        if not changes:
            return
        s.add(user)
        s.flush()
        if _active_admin_count(s) == 0:
            s.rollback()
            raise ValueError('En az bir aktif Yönetici kalmalı.')
        if user_id == by.id and not active:
            s.rollback()
            raise ValueError('Kendi hesabınızı pasife alamazsınız.')
        s.commit()
    audit.log('duzenle', user=by, entity='kullanici', entity_id=user_id,
              summary=f'Kullanıcı güncellendi: {user.username}', changes=changes)


def save_role(role_id: int | None, *, name: str, description: str, perms: list[str], by: CurrentUser) -> Role:
    name = name.strip()
    if not name:
        raise ValueError('Rol adı boş olamaz.')
    with session() as s:
        clash = s.exec(select(Role).where(Role.name == name, Role.id != role_id)).first()
        if clash:
            raise ValueError('Bu isimde bir rol zaten var.')
        role = s.get(Role, role_id) if role_id else Role(name=name)
        if role is None:
            raise ValueError('Rol bulunamadı.')
        role.name = name
        role.description = description.strip()
        if not role.is_system:
            role.set_perms(perms)
        changes = audit.diff(role) if role_id else {}
        s.add(role)
        s.commit()
        s.refresh(role)
    audit.log('duzenle' if role_id else 'ekle', user=by, entity='rol', entity_id=role.id,
              summary=f'Rol {"güncellendi" if role_id else "eklendi"}: {role.name}', changes=changes)
    return role


def delete_role(role_id: int, by: CurrentUser) -> None:
    with session() as s:
        role = s.get(Role, role_id)
        if role is None:
            return
        if role.is_system:
            raise ValueError('Yönetici rolü silinemez.')
        in_use = s.exec(select(func.count()).select_from(User).where(User.role_id == role_id)).one()
        if in_use:
            raise ValueError(f'Bu rolde {in_use} kullanıcı var; önce rollerini değiştirin.')
        s.delete(role)
        s.commit()
    audit.log('sil', user=by, entity='rol', entity_id=role_id, summary=f'Rol silindi: {role.name}')
