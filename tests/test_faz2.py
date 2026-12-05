"""2. aşama: cari, stok, teklif."""
import pytest
from sqlmodel import select

from app.core import auth, settings
from app.core.db import session
from app.core.models import Role
from app.modules.cari import service as cari
from app.modules.stok import service as stok
from app.modules.stok.models import StokKategori
from app.modules.teklif import pdf, sablon
from app.modules.teklif import service as teklif


@pytest.fixture(scope='module')
def user():
    if auth.needs_setup():
        auth.create_first_admin('yonetici', 'Test', 'parola1')
    with session() as s:
        admin_role = s.exec(select(Role).where(Role.is_system == True)).one()  # noqa: E712
    try:
        auth.create_user('faz2', 'Faz İki', 'parola1', admin_role.id)
    except ValueError:
        pass
    return auth.authenticate('faz2', 'parola1')


# ------------------------------------------------------------------ şablon motoru
def test_olcu_parsing():
    v = sablon.olcu_degiskenleri('5x4')
    assert v['alan'] == 20 and v['cevre'] == 18 and v['encm'] == 500
    assert sablon.olcu_degiskenleri('5,5 x 4')['en'] == 5.5
    assert sablon.olcu_degiskenleri('550x400cm')['boy'] == 4
    assert sablon.olcu_degiskenleri('3')['alan'] == 9
    assert sablon.olcu_degiskenleri('abc') is None


def test_formula_evaluation_and_safety():
    v = sablon.olcu_degiskenleri('5x4')
    assert sablon.doldur('{yukari(boy)+1} adet, {en*2}m oluk, {alan}m²', v) == '5 adet, 10m oluk, 20m²'
    assert sablon.doldur('{yukari(en/1,2)+1}', v) == '6'
    assert sablon.doldur('Boyanacak yüzey: {alan}m²', None) == 'Boyanacak yüzey: …m²'
    assert sablon.doldur('{__import__("os")}', v) == '…'
    with pytest.raises(ValueError):
        sablon.hesapla('open("x")', v)


def test_profteklif_template_syntax():
    text = '''# GARAJ Kapama
anahtar: garaj, otopark
gorsel: a carport
kapsam: Boyut: {encm}x{boycm}cm
- 60x60x2,5mm kutu profil
- 60x60x2,5mm bükümlü {yukari(boy)+1} adet kutu profil
- {alan}m² beyaz polikarbon
fiyat: İmalat & İşçilik
not: Çelik aksam istenilen renkte boyanacaktır.
stok: M0001 {cevre*2}
'''
    [t] = sablon.parse(text)
    assert t.baslik == 'GARAJ Kapama' and t.anahtarlar == ['garaj', 'otopark']
    r = sablon.uygula(t, '5x4')
    assert r.kapsam == ['Boyut: 500x400cm']
    assert r.malzeme[0] == '60x60x2,5mm kutu profil'  # ondalık virgül korunur
    assert r.malzeme[1] == '60x60x2,5mm bükümlü 5 adet kutu profil'
    assert r.fiyat == 'İmalat & İşçilik' and r.stok == [('M0001', 36.0)]
    assert sablon.match_by_keyword([t], 'Ahmet bey otopark kapama') is t
    assert len(sablon.parse(sablon.DEFAULT_TEMPLATES)) >= 8


# ------------------------------------------------------------------ cari
def test_cari_codes_and_duplicate_tax_no(user):
    a = cari.save({'unvan': 'Malatya Belediyesi', 'vergi_no': '1234567890', 'il': 'Malatya'}, user)
    b = cari.save({'unvan': 'Demir Ticaret', 'tur': 'tedarikci'}, user)
    assert a.kod.startswith('C') and int(b.kod[1:]) == int(a.kod[1:]) + 1
    with pytest.raises(ValueError):
        cari.save({'unvan': 'Kopya', 'vergi_no': '1234567890'}, user)
    assert b.id in cari.options('tedarikci') and b.id not in cari.options('musteri')


# ------------------------------------------------------------------ stok
@pytest.fixture(scope='module')
def stock(user):
    cats = {c.ad: c.id for c in stok.categories()}
    depots = {d.ad: d.id for d in stok.depots()}
    profil = stok.save_material({'ad': '40x40x2 kutu profil', 'kategori_id': cats['Kutu profil'], 'birim': 'Metre',
                                 'alis_fiyati': 50, 'min_stok': 100}, user)
    hasir = stok.save_material({'ad': '5mm tel hasır', 'kategori_id': cats['Tel / Hasır'], 'birim': 'm²',
                                'alis_fiyati': 120}, user)
    kafes = stok.save_material({'ad': 'Köpek kafesi 2x1', 'kategori_id': cats['Köpek kafesi'], 'birim': 'Adet'}, user)
    return {'profil': profil, 'hasir': hasir, 'kafes': kafes, 'ham': depots['Hammadde Deposu'],
            'mamul': depots['Mamul Deposu'], 'boya': depots['Boyahane']}


def test_default_categories_and_depots():
    with session() as s:
        tops = s.exec(select(StokKategori).where(StokKategori.ust_id == None)).all()  # noqa: E711
    assert {'Hammadde', 'Boya', 'Mamul'} <= {c.ad for c in tops}
    assert len(stok.depots()) == 3


def test_movements_average_cost_and_negative_block(user, stock):
    p, ham, boya = stock['profil'], stock['ham'], stock['boya']
    stok.add_movement(tur='giris', malzeme_id=p.id, depo_id=ham, miktar=100, birim_maliyet=50, user=user)
    stok.add_movement(tur='giris', malzeme_id=p.id, depo_id=ham, miktar=100, birim_maliyet=70, user=user)
    assert stok.get(p.id).ortalama_maliyet == 60
    stok.add_movement(tur='transfer', malzeme_id=p.id, depo_id=ham, hedef_depo_id=boya, miktar=30, user=user)
    assert stok.quantity(p.id, ham) == 170 and stok.quantity(p.id, boya) == 30 and stok.quantity(p.id) == 200
    with pytest.raises(ValueError, match='yetersiz'):
        stok.add_movement(tur='cikis', malzeme_id=p.id, depo_id=boya, miktar=31, user=user)
    grup = stok.add_movement(tur='fire', malzeme_id=p.id, depo_id=boya, miktar=5, user=user)
    stok.delete_movement_group(grup, user)
    assert stok.quantity(p.id, boya) == 30
    assert p.id not in {m.id for m, _ in stok.critical()}


def test_recipe_production_and_count(user, stock):
    p, h, k = stock['profil'], stock['hasir'], stock['kafes']
    stok.add_movement(tur='giris', malzeme_id=h.id, depo_id=stock['ham'], miktar=10, birim_maliyet=120, user=user)
    stok.save_recipe_line(k.id, p.id, 12, 'çerçeve', user)
    stok.save_recipe_line(k.id, h.id, 2, '', user)
    assert stok.recipe_cost(k.id) == 12 * 60 + 2 * 120
    stok.produce(k.id, 2, stock['ham'], stock['mamul'], user)
    assert stok.quantity(k.id, stock['mamul']) == 2
    assert stok.quantity(p.id, stock['ham']) == 170 - 24
    assert stok.get(k.id).ortalama_maliyet == 960
    with pytest.raises(ValueError):
        stok.produce(k.id, 100, stock['ham'], stock['mamul'], user)  # bileşen yetersiz
    changed = stok.apply_count(stock['ham'], {h.id: 5}, user)
    assert changed == 1 and stok.quantity(h.id, stock['ham']) == 5


# ------------------------------------------------------------------ teklif
def test_offer_numbering_template_totals_and_pdf(user, stock):
    settings.set('teklif.baslangic_no', 355, user)
    c = cari.save({'unvan': 'Ahmet Yılmaz', 'il': 'Sivas', 'adres': 'Merkez'}, user)
    t = teklif.create(user, c.id)
    assert t.no == '00355' and t.musteri == 'Ahmet Yılmaz' and 'Sivas' in t.adres
    [k] = teklif.items(t.id)
    teklif.update_item(k.id, {'olcu': '5x4'}, user)
    k = teklif.apply_template(k.id, 'GARAJ Kapama', user)
    assert 'Boyut: 500x400cm' in k.kapsam and k.fiyat_etiketi == 'İmalat & İşçilik'
    teklif.update_item(k.id, {'tutar': 90000, 'kdv_mod': 'arti', 'kdv_orani': 20,
                              'stok_kalemleri': [[stock['profil'].kod, 10]]}, user)
    k2 = teklif.add_item(t.id, user, 'ELEKTROSTATİK TOZ BOYA')
    teklif.update_item(k2.id, {'tutar': 12000, 'kdv_mod': 'dahil'}, user)
    tot = teklif.totals(t.id)
    assert tot.net == 90000 + 10000 and tot.kdv == 18000 + 2000 and tot.genel == 108000 + 12000
    assert tot.maliyet == 600 and tot.kar == 100000 - 600
    teklif.move_item(k2.id, -1)
    assert [x.id for x in teklif.items(t.id)] == [k2.id, k.id]

    data = pdf.build(teklif.get(t.id), teklif.items(t.id))
    assert data.startswith(b'%PDF') and len(data) > 3000
    assert teklif.next_no() == '00356'


def test_revision_locks_old_and_copy_gets_new_number(user):
    t = teklif.create(user)
    teklif.set_status(t.id, 'gonderildi', user)
    r1 = teklif.create_revision(t.id, user)
    assert r1.no == t.no and r1.rev == 1 and r1.gorunen_no == f'{t.no}-R1'
    assert teklif.get(t.id).kilitli
    with pytest.raises(ValueError):
        teklif.update(t.id, {'konu': 'değişmemeli'}, user)
    assert len(teklif.items(r1.id)) == len(teklif.items(t.id))
    cp = teklif.copy(r1.id, user)
    assert cp.no != t.no and cp.rev == 0
    teklif.delete(r1.id, user)  # taslak revizyon silinince eski sürüm açılır
    assert not teklif.get(t.id).kilitli


def test_editor_html_to_pdf_lines():
    html = 'İlk satır<div><b>Kalın</b> ve <i>italik</i></div><div><font color="#ff0000">kırmızı</font></div><div><br></div>'
    lines = pdf.html_lines(html)
    assert lines == ['İlk satır', '<b>Kalın</b> ve <i>italik</i>', '<font color="#ff0000">kırmızı</font>']
    assert pdf.html_lines('<div>a &lt; b &amp; c</div>') == ['a &lt; b &amp; c']
    assert pdf.plain_lines('<div><u>x</u></div>') == ['x']
