import zipfile

import pytest
from sqlmodel import select

from app.core import audit, auth, backup, config, files, registry, settings, users
from app.core.db import session
from app.core.formatting import para, tarih
from app.core.models import Role, User
from app.core.permissions import CurrentUser
from app.core.security import hash_password, verify_password


def admin_role_id():
    with session() as s:
        return s.exec(select(Role).where(Role.is_system == True)).one().id  # noqa: E712


def test_password_hash_roundtrip():
    h = hash_password('gizli123')
    assert verify_password('gizli123', h)
    assert not verify_password('yanlis', h)
    assert not verify_password('x', 'bozuk')


def test_formatting_tr():
    assert para(1234.5) == '1.234,50 ₺'
    from datetime import date
    assert tarih(date(2026, 12, 5)) == '05.12.2026'


def test_modules_discovered_and_grouped():
    ids = {m.id for m in registry.modules()}
    assert {'pano', 'sistem', 'cari', 'stok', 'teklif', 'isler', 'fatura', 'finans', 'personel', 'dokuman'} <= ids
    groups = [m.group for m in registry.modules()]
    order = [g for g, _ in registry.GROUPS]
    assert groups == sorted(groups, key=order.index)


def test_default_roles_seeded():
    with session() as s:
        names = {r.name for r in s.exec(select(Role))}
    assert 'Yönetici' in names and 'Puantaj / İK sorumlusu' in names


def test_first_admin_login_and_permissions():
    assert auth.needs_setup()
    auth.create_first_admin('Yonetici', 'Test Yönetici', 'parola1')
    assert not auth.needs_setup()
    with pytest.raises(ValueError):
        auth.create_first_admin('ikinci', '', 'parola1')
    assert auth.authenticate('yonetici', 'yanlis') is None
    user = auth.authenticate('YONETICI', 'parola1')
    assert user is not None and user.is_admin and user.can('stok.sil')


def test_role_permissions_and_last_admin_rule():
    admin = auth.authenticate('yonetici', 'parola1')
    with session() as s:
        ik = s.exec(select(Role).where(Role.name == 'Puantaj / İK sorumlusu')).one()
    u = auth.create_user('ayse', 'Ayşe', 'parola2', ik.id, by=admin)
    ayse = auth.load_user(u.id)
    assert ayse.can('personel.ekle') and not ayse.can('fatura.goruntule')
    # Son aktif yönetici pasife alınamaz
    with pytest.raises(ValueError):
        users.update_user(admin.id, full_name='x', role_id=admin_role_id(), active=False, by=ayse)
    with pytest.raises(ValueError):
        users.delete_role(ik.id, by=admin)  # rolde kullanıcı var


def test_settings_and_audit():
    admin = auth.authenticate('yonetici', 'parola1')
    assert settings.get('firma.unvan') == 'PROF COMPANY'
    settings.set('firma.telefon', '0422 000 00 00', admin)
    assert settings.get('firma.telefon') == '0422 000 00 00'
    entry = audit.recent(1, entity='ayar')[0]
    assert entry.username == 'yonetici' and 'firma.telefon' in entry.changes


def test_attachment_and_backup_restore():
    admin = auth.authenticate('yonetici', 'parola1')
    att = files.attach('test', 1, '../kötü:ad.pdf', b'%PDF-1.4 deneme', user=admin)
    assert '..' not in att.stored_path and files.absolute(att.stored_path).exists()
    with pytest.raises(ValueError):
        files.absolute('../../disari.txt')

    path = backup.create_backup('test', user=admin)
    with zipfile.ZipFile(path) as zf:
        assert 'vetelsan.db' in zf.namelist()
        assert any(n.startswith('dosyalar/test/') for n in zf.namelist())

    settings.set('firma.telefon', 'yedekten sonra', admin)
    backup.restore(path, user=admin)
    assert settings.get('firma.telefon') == '0422 000 00 00'
    assert files.absolute(att.stored_path).exists()
    with session() as s:
        assert s.exec(select(User).where(User.username == 'ayse')).first() is not None
    assert backup.list_backups()
    assert config.DB_PATH.exists()
