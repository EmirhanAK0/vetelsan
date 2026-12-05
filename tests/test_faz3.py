"""3. aşama: işler / üretim."""
from datetime import date, timedelta

import pytest
from sqlmodel import select

from app.core import auth, settings
from app.core.db import session
from app.core.models import Role
from app.modules.cari import service as cari
from app.modules.isler import service as isler
from app.modules.stok import service as stok
from app.modules.teklif import service as teklif


@pytest.fixture(scope='module')
def user():
    if auth.needs_setup():
        auth.create_first_admin('yonetici', 'Test', 'parola1')
    with session() as s:
        admin_role = s.exec(select(Role).where(Role.is_system == True)).one()  # noqa: E712
    try:
        auth.create_user('faz3', 'Faz Üç', 'parola1', admin_role.id)
    except ValueError:
        pass
    return auth.authenticate('faz3', 'parola1')


@pytest.fixture(scope='module')
def setup(user):
    cats = {c.ad: c.id for c in stok.categories()}
    depo = {d.ad: d.id for d in stok.depots()}['Hammadde Deposu']
    profil = stok.save_material({'ad': 'F3 kutu profil', 'kategori_id': cats['Kutu profil'], 'birim': 'Metre'}, user)
    stok.add_movement(tur='giris', malzeme_id=profil.id, depo_id=depo, miktar=50, birim_maliyet=40, user=user)
    musteri = cari.save({'unvan': 'Faz3 Belediyesi', 'il': 'Malatya', 'adres': 'Merkez'}, user)
    return {'profil': profil, 'depo': depo, 'cari': musteri}


def test_numbering_and_create(user, setup):
    j = isler.create({'ad': 'Kafes imalatı', 'tur': 'kafes', 'cari_id': setup['cari'].id}, user)
    assert j.no.startswith(f'İŞ-{date.today().year}-') and j.durum == isler.flow()[0]
    assert j.musteri == 'Faz3 Belediyesi' and 'Malatya' in j.adres and j.baslangic == date.today()
    assert isler.next_no() != j.no
    with pytest.raises(ValueError):
        isler.create({'ad': '  '}, user)
    with pytest.raises(ValueError):
        isler.create({'ad': 'x', 'tur': 'yok'}, user)


def test_status_flow_and_late(user):
    j = isler.create({'ad': 'Fason boya', 'tur': 'fason_boya', 'teslim': date.today() - timedelta(days=1)}, user)
    assert isler.is_late(j) and any(x.id == j.id for x in isler.late())
    j = isler.step(j.id, 1, user)
    assert j.durum == isler.flow()[1]
    j = isler.set_status(j.id, isler.done_status(), user)
    assert j.bitis == date.today() and j.parca_cikis == date.today() and not isler.is_late(j)
    j = isler.set_status(j.id, 'Kesim', user)
    assert j.bitis is None
    with pytest.raises(ValueError):
        isler.set_status(j.id, 'Uydurma', user)


def test_offer_to_job_and_material_consumption(user, setup):
    t = teklif.create(user, setup['cari'].id)
    [k] = teklif.items(t.id)
    teklif.update_item(k.id, {'baslik': 'KÖPEK KAFESİ', 'tutar': 20000, 'kdv_mod': 'arti',
                              'stok_kalemleri': [[setup['profil'].kod, 12]]}, user)
    j = isler.from_offer(t.id, user)
    assert j.teklif_id == t.id and j.tutar == 20000 and j.tur == 'kafes'
    assert teklif.get(t.id).durum == 'kabul'
    with pytest.raises(ValueError, match='zaten'):
        isler.from_offer(t.id, user)

    assert isler.offer_materials(j.id) == [(setup['profil'].kod, 12.0)]
    assert isler.consume_offer_materials(j.id, setup['depo'], user) == 1
    assert stok.quantity(setup['profil'].id, setup['depo']) == 38
    isler.add_labor(j.id, 'Ali', 10, 150, user)
    isler.add_expense(j.id, 'Nakliye', 500, user)
    c = isler.cost(j.id)
    assert (c.malzeme, c.iscilik, c.diger) == (480, 1500, 500)
    assert c.kar == 20000 - 2480 and isler.costs_by_id()[j.id].kar == c.kar

    with pytest.raises(ValueError, match='sarf'):
        isler.delete(j.id, user)
    [sarf] = isler.consumptions(j.id)
    isler.remove_consumption(sarf.id, user)
    assert stok.quantity(setup['profil'].id, setup['depo']) == 50
    isler.delete(j.id, user)
    assert isler.get(j.id) is None


def test_consumption_blocks_when_stock_short(user, setup):
    j = isler.create({'ad': 'Büyük iş'}, user)
    with pytest.raises(ValueError, match='yetersiz'):
        isler.add_consumption(j.id, setup['profil'].id, setup['depo'], 9999, user)
    assert isler.consumptions(j.id) == []


def test_custom_flow_setting(user):
    old = isler.flow()
    settings.set('isler.durumlar', ['Alındı', 'Boyahane', 'Hazır'], user)
    try:
        j = isler.create({'ad': 'Boya işi', 'tur': 'fason_boya'}, user)
        assert j.durum == 'Alındı' and isler.done_status() == 'Hazır'
        assert isler.statuses()[-2:] == ['Beklemede', 'İptal']
    finally:
        settings.set('isler.durumlar', old, user)
