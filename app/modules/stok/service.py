"""Stok iş kuralları: malzeme, hareket, ortalama maliyet, reçete, üretim, sayım."""
from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date

from sqlmodel import Session, col, func, or_, select

from app.core import audit, settings
from app.core.db import session
from app.core.permissions import CurrentUser

from .models import (CIKIS_TURLERI, GIRIS_TURLERI, HAREKET_TURLERI, Depo, Malzeme, ReceteSatir,
                     StokHareket, StokKategori)

MALZEME_FIELDS = ['ad', 'kategori_id', 'birim', 'marka', 'ral', 'barkod', 'alis_fiyati', 'satis_fiyati',
                  'kdv', 'min_stok', 'raf', 'notlar', 'aktif']

DEFAULT_CATEGORIES: list[tuple[str, str, list[str]]] = [
    ('Hammadde', 'hammadde', ['Kutu profil', 'Lama / Köşebent', 'Boru', 'Tel / Hasır', 'Sac', 'Yuvarlak demir']),
    ('Boya', 'boya', ['Elektrostatik toz boya', 'Astar', 'Kimyasal (yağ alma / fosfat)']),
    ('Sarf', 'sarf', ['Kaynak teli / gaz', 'Disk / Zımpara', 'Matkap ucu']),
    ('Aksesuar', 'aksesuar', ['Menteşe', 'Kilit / Mandal', 'Tekerlek', 'Tabla / Tepsi', 'Vida / Cıvata']),
    ('Yarı mamul', 'yari_mamul', ['Boyaya giden parça', 'Boyadan çıkan parça']),
    ('Mamul', 'mamul', ['Köpek kafesi', 'Kedi kafesi', 'Taşıma kafesi', 'Yakalama ekipmanı']),
]
DEFAULT_DEPOTS = ['Hammadde Deposu', 'Boyahane', 'Mamul Deposu']


def seed() -> None:
    with session() as s:
        if not s.exec(select(StokKategori)).first():
            for i, (name, tip, children) in enumerate(DEFAULT_CATEGORIES):
                parent = StokKategori(ad=name, tip=tip, sira=i)
                s.add(parent)
                s.flush()
                for j, child in enumerate(children):
                    s.add(StokKategori(ad=child, tip=tip, ust_id=parent.id, sira=j))
        if not s.exec(select(Depo)).first():
            for i, name in enumerate(DEFAULT_DEPOTS):
                s.add(Depo(ad=name, sira=i))
        s.commit()


# ------------------------------------------------------------------ tanımlar
def categories() -> list[StokKategori]:
    with session() as s:
        return list(s.exec(select(StokKategori).order_by(StokKategori.sira, StokKategori.ad)))


def category_paths() -> dict[int, str]:
    """{kategori_id: 'Hammadde › Kutu profil'}"""
    cats = {c.id: c for c in categories()}
    paths = {}
    for c in cats.values():
        parent = cats.get(c.ust_id) if c.ust_id else None
        paths[c.id] = f'{parent.ad} › {c.ad}' if parent else c.ad
    return dict(sorted(paths.items(), key=lambda kv: kv[1]))


def category_tip(kategori_id: int | None) -> str:
    if not kategori_id:
        return 'diger'
    with session() as s:
        c = s.get(StokKategori, kategori_id)
    return c.tip if c else 'diger'


def save_category(cat_id: int | None, ad: str, tip: str, ust_id: int | None, user: CurrentUser) -> StokKategori:
    if not ad.strip():
        raise ValueError('Kategori adı boş olamaz.')
    with session() as s:
        cat = s.get(StokKategori, cat_id) if cat_id else StokKategori(ad=ad)
        if ust_id and ust_id == cat_id:
            raise ValueError('Kategori kendi altında olamaz.')
        cat.ad, cat.tip, cat.ust_id = ad.strip(), tip, ust_id
        s.add(cat)
        s.commit()
        s.refresh(cat)
    audit.log('duzenle' if cat_id else 'ekle', user=user, entity='stok_kategori', entity_id=cat.id,
              summary=f'Kategori kaydedildi: {cat.ad}')
    return cat


def depots(only_active: bool = True) -> list[Depo]:
    with session() as s:
        q = select(Depo).order_by(Depo.sira, Depo.ad)
        if only_active:
            q = q.where(Depo.aktif == True)  # noqa: E712
        return list(s.exec(q))


def save_depot(depo_id: int | None, ad: str, aciklama: str, aktif: bool, user: CurrentUser) -> Depo:
    if not ad.strip():
        raise ValueError('Depo adı boş olamaz.')
    with session() as s:
        if s.exec(select(Depo).where(Depo.ad == ad.strip(), Depo.id != depo_id)).first():
            raise ValueError('Bu isimde depo var.')
        d = s.get(Depo, depo_id) if depo_id else Depo(ad=ad)
        d.ad, d.aciklama, d.aktif = ad.strip(), aciklama.strip(), aktif
        s.add(d)
        s.commit()
        s.refresh(d)
    audit.log('duzenle' if depo_id else 'ekle', user=user, entity='depo', entity_id=d.id,
              summary=f'Depo kaydedildi: {d.ad}')
    return d


# ------------------------------------------------------------------ malzeme
def next_code() -> str:
    with session() as s:
        codes = s.exec(select(Malzeme.kod).where(col(Malzeme.kod).like('M%'))).all()
    nums = [int(c[1:]) for c in codes if c[1:].isdigit()]
    return f'M{(max(nums) + 1) if nums else 1:04d}'


def get(malzeme_id: int) -> Malzeme | None:
    with session() as s:
        return s.get(Malzeme, malzeme_id)


def get_by_code(kod: str) -> Malzeme | None:
    with session() as s:
        return s.exec(select(Malzeme).where(Malzeme.kod == kod.strip())).first()


def list_materials(include_passive: bool = True) -> list[Malzeme]:
    with session() as s:
        q = select(Malzeme).order_by(Malzeme.kod)
        if not include_passive:
            q = q.where(Malzeme.aktif == True)  # noqa: E712
        return list(s.exec(q))


def material_options() -> dict[int, str]:
    return {m.id: f'{m.kod} · {m.ad}' for m in list_materials(include_passive=False)}


def save_material(data: dict, user: CurrentUser, malzeme_id: int | None = None) -> Malzeme:
    ad = (data.get('ad') or '').strip()
    if not ad:
        raise ValueError('Malzeme adı boş olamaz.')
    kod = (data.get('kod') or '').strip().upper()
    for f in ('alis_fiyati', 'satis_fiyati', 'min_stok'):
        if (data.get(f) or 0) < 0:
            raise ValueError('Fiyat ve miktarlar negatif olamaz.')
    with session() as s:
        if malzeme_id:
            m = s.get(Malzeme, malzeme_id)
            if m is None:
                raise ValueError('Malzeme bulunamadı.')
        else:
            kod = kod or next_code()
            if s.exec(select(Malzeme).where(Malzeme.kod == kod)).first():
                raise ValueError(f'{kod} kodu kullanılıyor.')
            m = Malzeme(kod=kod, ad=ad)
        for f in MALZEME_FIELDS:
            if f in data:
                value = data[f]
                if f in ('alis_fiyati', 'satis_fiyati', 'min_stok'):
                    value = float(value or 0)
                if f == 'kdv':
                    value = int(value or 0)
                setattr(m, f, value.strip() if isinstance(value, str) else value)
        changes = audit.diff(m) if malzeme_id else {}
        s.add(m)
        s.commit()
        s.refresh(m)
    if not malzeme_id:
        audit.log('ekle', user=user, entity='malzeme', entity_id=m.id, summary=f'Malzeme eklendi: {m.kod} {m.ad}')
    elif changes:
        audit.log('duzenle', user=user, entity='malzeme', entity_id=m.id,
                  summary=f'Malzeme güncellendi: {m.kod} {m.ad}', changes=changes)
    return m


def search(text: str, limit: int = 10) -> list[Malzeme]:
    like = f'%{text}%'
    with session() as s:
        q = select(Malzeme).where(or_(col(Malzeme.ad).like(like), col(Malzeme.kod).like(like),
                                      col(Malzeme.barkod).like(like), col(Malzeme.ral).like(like)))
        return list(s.exec(q.limit(limit)))


# ------------------------------------------------------------------ stok miktarları
def levels() -> dict[int, dict[int, float]]:
    """{malzeme_id: {depo_id: miktar}}"""
    result: dict[int, dict[int, float]] = defaultdict(dict)
    with session() as s:
        rows = s.exec(select(StokHareket.malzeme_id, StokHareket.depo_id, func.sum(StokHareket.miktar))
                      .group_by(StokHareket.malzeme_id, StokHareket.depo_id)).all()
    for mid, did, qty in rows:
        result[mid][did] = round(qty or 0, 4)
    return result


def _qty(s: Session, malzeme_id: int, depo_id: int | None = None) -> float:
    q = select(func.coalesce(func.sum(StokHareket.miktar), 0)).where(StokHareket.malzeme_id == malzeme_id)
    if depo_id is not None:
        q = q.where(StokHareket.depo_id == depo_id)
    return float(s.exec(q).one() or 0)


def quantity(malzeme_id: int, depo_id: int | None = None) -> float:
    with session() as s:
        return round(_qty(s, malzeme_id, depo_id), 4)


def critical() -> list[tuple[Malzeme, float]]:
    lv = levels()
    out = []
    for m in list_materials(include_passive=False):
        total = sum(lv.get(m.id, {}).values())
        if m.min_stok > 0 and total < m.min_stok:
            out.append((m, total))
    return out


def movements(malzeme_id: int | None = None, limit: int = 2000) -> list[StokHareket]:
    with session() as s:
        q = select(StokHareket).order_by(col(StokHareket.tarih).desc(), col(StokHareket.id).desc())
        if malzeme_id:
            q = q.where(StokHareket.malzeme_id == malzeme_id)
        return list(s.exec(q.limit(limit)))


# ------------------------------------------------------------------ hareket kaydı
def _allow_negative() -> bool:
    return bool(settings.get('stok.eksi_stoga_izin', False))


def _add_row(s: Session, *, tur: str, m: Malzeme, depo_id: int, miktar: float, birim_maliyet: float,
             tarih: date, belge_no: str, cari_id: int | None, aciklama: str, grup: str, user: CurrentUser) -> None:
    if miktar < 0 and not _allow_negative():
        available = _qty(s, m.id, depo_id)
        if available + miktar < -1e-9:
            depo = s.get(Depo, depo_id)
            raise ValueError(f'{m.kod} {m.ad}: {depo.ad if depo else "depo"} stoğu yetersiz '
                             f'(mevcut {available:g} {m.birim}, istenen {-miktar:g}).')
    if miktar > 0 and birim_maliyet > 0:
        # Ağırlıklı ortalama maliyet (tüm depolar)
        current = max(_qty(s, m.id), 0)
        m.ortalama_maliyet = round(((current * m.maliyet) + miktar * birim_maliyet) / (current + miktar), 4)
        s.add(m)
    s.add(StokHareket(tarih=tarih, tur=tur, malzeme_id=m.id, depo_id=depo_id, miktar=round(miktar, 4),
                      birim_maliyet=birim_maliyet or m.maliyet, belge_no=belge_no, cari_id=cari_id,
                      aciklama=aciklama, grup=grup, kullanici=user.username))


def add_movement(*, tur: str, malzeme_id: int, depo_id: int, miktar: float, user: CurrentUser,
                 hedef_depo_id: int | None = None, birim_maliyet: float = 0, tarih: date | None = None,
                 belge_no: str = '', cari_id: int | None = None, aciklama: str = '') -> str:
    """Tek bir stok hareketi; miktar her zaman pozitif girilir, işareti türe göre belirlenir."""
    if tur not in HAREKET_TURLERI or tur in ('uretim_giris', 'uretim_cikis', 'sayim'):
        raise ValueError('Bu hareket türü buradan girilemez.')
    if not miktar or miktar <= 0:
        raise ValueError('Miktar sıfırdan büyük olmalı.')
    if tur == 'transfer' and (not hedef_depo_id or hedef_depo_id == depo_id):
        raise ValueError('Transfer için farklı bir hedef depo seçin.')
    tarih = tarih or date.today()
    grup = uuid.uuid4().hex[:12]
    with session() as s:
        m = s.get(Malzeme, malzeme_id)
        if m is None:
            raise ValueError('Malzeme bulunamadı.')
        common = dict(m=m, tarih=tarih, belge_no=belge_no.strip(), cari_id=cari_id, aciklama=aciklama.strip(),
                      grup=grup, user=user)
        if tur in GIRIS_TURLERI:
            _add_row(s, tur=tur, depo_id=depo_id, miktar=miktar, birim_maliyet=birim_maliyet, **common)
        elif tur in CIKIS_TURLERI:
            _add_row(s, tur=tur, depo_id=depo_id, miktar=-miktar, birim_maliyet=m.maliyet, **common)
        else:  # transfer
            _add_row(s, tur=tur, depo_id=depo_id, miktar=-miktar, birim_maliyet=m.maliyet, **common)
            _add_row(s, tur=tur, depo_id=hedef_depo_id, miktar=miktar, birim_maliyet=0, **common)
        s.commit()
    audit.log('ekle', user=user, entity='malzeme', entity_id=malzeme_id,
              summary=f'Stok hareketi: {HAREKET_TURLERI[tur]} {miktar:g} {m.birim} ({m.kod})')
    return grup


def delete_movement_group(grup: str, user: CurrentUser) -> None:
    """Hatalı girilen hareketi (transfer/üretim ise bağlı satırlarıyla) geri alır."""
    with session() as s:
        rows = list(s.exec(select(StokHareket).where(StokHareket.grup == grup)))
        if not rows:
            return
        if not _allow_negative():
            for r in rows:
                if r.miktar > 0 and _qty(s, r.malzeme_id, r.depo_id) - r.miktar < -1e-9:
                    m = s.get(Malzeme, r.malzeme_id)
                    raise ValueError(f'{m.kod}: bu giriş kullanılmış, silinirse stok eksiye düşer.')
        for r in rows:
            s.delete(r)
        s.commit()
    audit.log('sil', user=user, entity='malzeme', entity_id=rows[0].malzeme_id,
              summary=f'Stok hareketi silindi ({HAREKET_TURLERI.get(rows[0].tur, rows[0].tur)})')


# ------------------------------------------------------------------ reçete ve üretim
def recipe(mamul_id: int) -> list[tuple[ReceteSatir, Malzeme]]:
    with session() as s:
        return list(s.exec(select(ReceteSatir, Malzeme).join(Malzeme, ReceteSatir.bilesen_id == Malzeme.id)
                           .where(ReceteSatir.mamul_id == mamul_id).order_by(ReceteSatir.id)))


def save_recipe_line(mamul_id: int, bilesen_id: int, miktar: float, aciklama: str, user: CurrentUser,
                     line_id: int | None = None) -> None:
    if bilesen_id == mamul_id:
        raise ValueError('Mamul kendi reçetesinde olamaz.')
    if not miktar or miktar <= 0:
        raise ValueError('Miktar sıfırdan büyük olmalı.')
    with session() as s:
        line = s.get(ReceteSatir, line_id) if line_id else ReceteSatir(mamul_id=mamul_id, bilesen_id=bilesen_id,
                                                                     miktar=miktar)
        line.bilesen_id, line.miktar, line.aciklama = bilesen_id, miktar, aciklama.strip()
        s.add(line)
        s.commit()
    audit.log('duzenle', user=user, entity='malzeme', entity_id=mamul_id, summary='Reçete güncellendi')


def delete_recipe_line(line_id: int, user: CurrentUser) -> None:
    with session() as s:
        line = s.get(ReceteSatir, line_id)
        if line:
            s.delete(line)
            s.commit()
            audit.log('duzenle', user=user, entity='malzeme', entity_id=line.mamul_id, summary='Reçete satırı silindi')


def recipe_cost(mamul_id: int, _seen: frozenset = frozenset()) -> float:
    """Reçeteden birim maliyet; alt reçeteleri olan bileşenler için iç içe hesaplar."""
    if mamul_id in _seen:
        raise ValueError('Reçetede döngü var.')
    total = 0.0
    for line, bilesen in recipe(mamul_id):
        sub = recipe(bilesen.id)
        unit = recipe_cost(bilesen.id, _seen | {mamul_id}) if sub and not bilesen.ortalama_maliyet else bilesen.maliyet
        total += unit * line.miktar
    return round(total, 4)


def produce(mamul_id: int, adet: float, kaynak_depo_id: int, hedef_depo_id: int, user: CurrentUser,
            aciklama: str = '', tarih: date | None = None) -> str:
    """Reçeteye göre bileşenleri düşer, mamulü stoğa ekler."""
    if not adet or adet <= 0:
        raise ValueError('Üretim adedi sıfırdan büyük olmalı.')
    lines = recipe(mamul_id)
    if not lines:
        raise ValueError('Bu malzemenin reçetesi yok.')
    tarih = tarih or date.today()
    grup = uuid.uuid4().hex[:12]
    with session() as s:
        mamul = s.get(Malzeme, mamul_id)
        total_cost = 0.0
        for line, _b in lines:
            b = s.get(Malzeme, line.bilesen_id)
            qty = line.miktar * adet
            total_cost += b.maliyet * qty
            _add_row(s, tur='uretim_cikis', m=b, depo_id=kaynak_depo_id, miktar=-qty, birim_maliyet=b.maliyet,
                     tarih=tarih, belge_no='', cari_id=None, aciklama=aciklama or f'{mamul.kod} üretimi',
                     grup=grup, user=user)
        _add_row(s, tur='uretim_giris', m=mamul, depo_id=hedef_depo_id, miktar=adet,
                 birim_maliyet=round(total_cost / adet, 4), tarih=tarih, belge_no='', cari_id=None,
                 aciklama=aciklama, grup=grup, user=user)
        s.commit()
    audit.log('ekle', user=user, entity='malzeme', entity_id=mamul_id,
              summary=f'Üretim: {adet:g} {mamul.birim} {mamul.kod} {mamul.ad}')
    return grup


# ------------------------------------------------------------------ sayım
def apply_count(depo_id: int, counted: dict[int, float], user: CurrentUser, aciklama: str = '') -> int:
    """Sayılan miktarları sisteme yazar; fark kadar 'sayim' hareketi oluşturur. Değişen kalem sayısını döndürür."""
    grup = uuid.uuid4().hex[:12]
    changed = 0
    with session() as s:
        for mid, qty in counted.items():
            if qty is None:
                continue
            if qty < 0:
                raise ValueError('Sayılan miktar negatif olamaz.')
            m = s.get(Malzeme, mid)
            diff = round(qty - _qty(s, mid, depo_id), 4)
            if abs(diff) < 1e-9:
                continue
            s.add(StokHareket(tur='sayim', malzeme_id=mid, depo_id=depo_id, miktar=diff, birim_maliyet=m.maliyet,
                              aciklama=aciklama or 'Sayım', grup=grup, kullanici=user.username))
            changed += 1
        s.commit()
    if changed:
        depo = next((d for d in depots(False) if d.id == depo_id), None)
        audit.log('ekle', user=user, entity='depo', entity_id=depo_id,
                  summary=f'Sayım işlendi: {depo.ad if depo else depo_id}, {changed} kalem düzeltildi')
    return changed
