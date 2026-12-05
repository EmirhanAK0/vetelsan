"""Kullanıcı girişi, oturum ve parola işlemleri."""
from __future__ import annotations

import time

from nicegui import app
from sqlmodel import func, select

from . import audit, settings
from .db import session
from .models import Role, User, simdi
from .permissions import CurrentUser
from .security import hash_password, password_problem, verify_password


def needs_setup() -> bool:
    with session() as s:
        return (s.exec(select(func.count()).select_from(User)).one() or 0) == 0


def _to_current(user: User, role: Role) -> CurrentUser:
    return CurrentUser(id=user.id, username=user.username, full_name=user.full_name,
                       role_name=role.name, perms=frozenset(role.perm_list()))


def load_user(user_id: int) -> CurrentUser | None:
    with session() as s:
        user = s.get(User, user_id)
        if user is None or not user.active:
            return None
        role = s.get(Role, user.role_id)
        return _to_current(user, role) if role else None


def create_user(username: str, full_name: str, password: str, role_id: int,
                by: CurrentUser | None = None) -> User:
    username = username.strip().lower()
    if not username:
        raise ValueError('Kullanıcı adı boş olamaz.')
    if problem := password_problem(password):
        raise ValueError(problem)
    with session() as s:
        if s.exec(select(User).where(User.username == username)).first():
            raise ValueError('Bu kullanıcı adı zaten var.')
        user = User(username=username, full_name=full_name.strip(),
                    password_hash=hash_password(password), role_id=role_id)
        s.add(user)
        s.commit()
        s.refresh(user)
    audit.log('ekle', user=by or user, entity='kullanici', entity_id=user.id,
              summary=f'Kullanıcı eklendi: {username}')
    return user


def create_first_admin(username: str, full_name: str, password: str) -> User:
    if not needs_setup():
        raise ValueError('Kurulum zaten yapılmış.')
    with session() as s:
        admin_role = s.exec(select(Role).where(Role.is_system == True)).first()  # noqa: E712
    if admin_role is None:
        raise RuntimeError('Yönetici rolü bulunamadı.')
    return create_user(username, full_name, password, admin_role.id)


def authenticate(username: str, password: str) -> CurrentUser | None:
    username = username.strip().lower()
    with session() as s:
        user = s.exec(select(User).where(User.username == username)).first()
        if user is None or not user.active or not verify_password(password, user.password_hash):
            audit.log('hatali_giris', entity='kullanici', entity_id=username,
                      summary=f'Hatalı giriş denemesi: {username}')
            return None
        user.last_login = simdi()
        s.add(user)
        s.commit()
        user_id = user.id
    current = load_user(user_id)
    audit.log('giris', user=current, entity='kullanici', entity_id=user_id, summary='Giriş yapıldı')
    return current


def start_session(user: CurrentUser) -> None:
    app.storage.user['uid'] = user.id
    app.storage.user['seen'] = time.time()


def current_user() -> CurrentUser | None:
    """Oturumdaki kullanıcı; zaman aşımı veya pasif kullanıcıda None."""
    uid = app.storage.user.get('uid')
    if not uid:
        return None
    timeout = float(settings.get('sistem.oturum_suresi_saat') or 10) * 3600
    if time.time() - float(app.storage.user.get('seen') or 0) > timeout:
        app.storage.user.pop('uid', None)
        return None
    user = load_user(uid)
    if user is None:
        app.storage.user.pop('uid', None)
        return None
    app.storage.user['seen'] = time.time()
    return user


def logout(user: CurrentUser | None) -> None:
    if user:
        audit.log('cikis', user=user, entity='kullanici', entity_id=user.id, summary='Çıkış yapıldı')
    app.storage.user.pop('uid', None)


def change_password(user_id: int, new_password: str, by: CurrentUser,
                    old_password: str | None = None) -> None:
    if problem := password_problem(new_password):
        raise ValueError(problem)
    with session() as s:
        user = s.get(User, user_id)
        if user is None:
            raise ValueError('Kullanıcı bulunamadı.')
        if old_password is not None and not verify_password(old_password, user.password_hash):
            raise ValueError('Mevcut parola hatalı.')
        user.password_hash = hash_password(new_password)
        s.add(user)
        s.commit()
    audit.log('duzenle', user=by, entity='kullanici', entity_id=user_id,
              summary=f'Parola değiştirildi: {user.username}')
