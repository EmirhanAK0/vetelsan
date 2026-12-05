"""İşler / üretim iş kuralları: iş kartı, durum akışı, tekliften iş, malzeme sarfı, işçilik, gider, maliyet."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from sqlmodel import col, or_, select

from app.core import audit, settings
from app.core.db import session
from app.core.models import simdi
from app.core.permissions import CurrentUser

from .models import BEKLEMEDE, IPTAL, IS_TURLERI, IsGider, IsIscilik, IsKaydi, IsNot, IsSarf

settings.DEFAULTS.update({
    'isler.durumlar': ['Sipariş alındı', 'Kesim', 'Kaynak / İmalat', 'Boya', 'Montaj / Paketleme', 'Teslim edildi'],
    'isler.saat_ucreti': 0,
    'isler.yaklasan_gun': 3,
})

IS_FIELDS = ['ad', 'tur', 'oncelik', 'cari_id', 'musteri', 'adres', 'teklif_id', 'tutar', 'baslangic', 'teslim',
             'bitis', 'sorumlu', 'aciklama', 'parca_adedi', 'boya_m2', 'ral', 'parca_giris', 'parca_cikis']


# ------------------------------------------------------------------ durumlar
def flow() -> list[str]:
    """Ayarlanabilir üretim akışı; son adım 'teslim' sayılır."""
    steps = [s.strip() for s in (settings.get('isler.durumlar') or []) if s and s.strip()]
    return steps or ['Sipariş alındı', 'Teslim edildi']


def statuses() -> list[str]:
    return flow() + [BEKLEMEDE, IPTAL]


def done_status() -> str:
    return flow()[-1]


def is_open(j: IsKaydi) -> bool:
    return j.durum not in (done_status(), IPTAL)


def is_late(j: IsKaydi, today: date | None = None) -> bool:
    return bool(j.teslim and is_open(j) and j.teslim < (today or date.today()))


# ------------------------------------------------------------------ okuma
def next_no(year: int | None = None) -> str:
    year = year or date.today().year
    prefix = f'İŞ-{year}-'
    with session() as s:
        nos = s.exec(select(IsKaydi.no).where(col(IsKaydi.no).like(f'{prefix}%'))).all()
    nums = [int(n[len(prefix):]) for n in nos if n[len(prefix):].isdigit()]
    return f'{prefix}{(max(nums) + 1) if nums else 1:03d}'


def get(is_id: int) -> IsKaydi | None:
    with session() as s:
        return s.get(IsKaydi, is_id)


def list_all(cari_id: int | None = None, teklif_id: int | None = None) -> list[IsKaydi]:
    with session() as s:
        q = select(IsKaydi).order_by(col(IsKaydi.id).desc())
        if cari_id:
            q = q.where(IsKaydi.cari_id == cari_id)
        if teklif_id:
            q = q.where(IsKaydi.teklif_id == teklif_id)
        return list(s.exec(q))


def for_offer(teklif_id: int) -> IsKaydi | None:
    """Teklife (veya aynı teklifin başka bir revizyonuna) bağlı iş."""
    from app.modules.teklif import service as teklif
    t = teklif.get(teklif_id)
    ids = [r.id for r in teklif.revisions(t)] if t else [teklif_id]
    with session() as s:
        return s.exec(select(IsKaydi).where(col(IsKaydi.teklif_id).in_(ids))).first()


def search(text: str, limit: int = 10) -> list[IsKaydi]:
    like = f'%{text}%'
    with session() as s:
        q = select(IsKaydi).where(or_(col(IsKaydi.no).like(like), col(IsKaydi.ad).like(like),
                                      col(IsKaydi.musteri).like(like), col(IsKaydi.ral).like(like)))
        return list(s.exec(q.order_by(col(IsKaydi.id).desc()).limit(limit)))


def consumptions(is_id: int) -> list[IsSarf]:
    with session() as s:
        return list(s.exec(select(IsSarf).where(IsSarf.is_id == is_id).order_by(IsSarf.tarih, IsSarf.id)))


def labor(is_id: int) -> list[IsIscilik]:
    with session() as s:
        return list(s.exec(select(IsIscilik).where(IsIscilik.is_id == is_id).order_by(IsIscilik.tarih, IsIscilik.id)))


def expenses(is_id: int) -> list[IsGider]:
    with session() as s:
        return list(s.exec(select(IsGider).where(IsGider.is_id == is_id).order_by(IsGider.tarih, IsGider.id)))


def notes(is_id: int) -> list[IsNot]:
    with session() as s:
        return list(s.exec(select(IsNot).where(IsNot.is_id == is_id).order_by(col(IsNot.at).desc())))


# ------------------------------------------------------------------ maliyet
@dataclass
class Maliyet:
    gelir: float
    malzeme: float
    iscilik: float
    diger: float

    @property
    def toplam(self) -> float:
        return round(self.malzeme + self.iscilik + self.diger, 2)

    @property
    def kar(self) -> float:
        return round(self.gelir - self.toplam, 2)

    @property
    def marj(self) -> float | None:
        return round(self.kar / self.gelir * 100, 1) if self.gelir else None


def costs_by_id() -> dict[int, Maliyet]:
    """Tüm işlerin maliyet özeti (liste ve raporlar için tek seferde)."""
    mat: dict[int, float] = defaultdict(float)
    lab: dict[int, float] = defaultdict(float)
    oth: dict[int, float] = defaultdict(float)
    with session() as s:
        for r in s.exec(select(IsSarf)):
            mat[r.is_id] += r.miktar * r.birim_maliyet
        for r in s.exec(select(IsIscilik)):
            lab[r.is_id] += r.saat * r.saat_ucreti
        for r in s.exec(select(IsGider)):
            oth[r.is_id] += r.tutar
        jobs = list(s.exec(select(IsKaydi)))
    return {j.id: Maliyet(round(j.tutar or 0, 2), round(mat[j.id], 2), round(lab[j.id], 2), round(oth[j.id], 2))
            for j in jobs}


def cost(is_id: int) -> Maliyet:
    j = get(is_id)
    mat = sum(r.miktar * r.birim_maliyet for r in consumptions(is_id))
    lab = sum(r.saat * r.saat_ucreti for r in labor(is_id))
    oth = sum(r.tutar for r in expenses(is_id))
    return Maliyet(round(j.tutar or 0, 2) if j else 0, round(mat, 2), round(lab, 2), round(oth, 2))


# ------------------------------------------------------------------ yazma
def _clean(data: dict) -> dict:
    out = {}
    for f in IS_FIELDS:
        if f not in data:
            continue
        v = data[f]
        if f in ('tutar', 'parca_adedi', 'boya_m2'):
            v = float(v or 0)
            if v < 0:
                raise ValueError('Tutar ve miktarlar negatif olamaz.')
        elif f in ('cari_id', 'teklif_id'):
            v = int(v) if v else None
        elif f in ('baslangic', 'teslim', 'bitis', 'parca_giris', 'parca_cikis'):
            v = v or None
        elif isinstance(v, str):
            v = v.strip()
        out[f] = v
    if 'tur' in out and out['tur'] not in IS_TURLERI:
        raise ValueError('Geçersiz iş türü.')
    return out


def _fill_customer(j: IsKaydi) -> None:
    if j.cari_id and not j.musteri:
        from app.modules.cari import service as cari
        c = cari.get(j.cari_id)
        if c:
            j.musteri = c.unvan
            j.adres = j.adres or c.tam_adres


def create(data: dict, user: CurrentUser) -> IsKaydi:
    values = _clean(data)
    if not (values.get('ad') or '').strip():
        raise ValueError('İş adı boş olamaz.')
    with session() as s:
        j = IsKaydi(no=next_no(), durum=flow()[0], **values)
        if j.baslangic is None:
            j.baslangic = date.today()
        _fill_customer(j)
        s.add(j)
        s.commit()
        s.refresh(j)
    audit.log('ekle', user=user, entity='is', entity_id=j.id, summary=f'İş açıldı: {j.no} {j.ad}')
    return j


def update(is_id: int, data: dict, user: CurrentUser) -> IsKaydi:
    values = _clean(data)
    if 'ad' in values and not values['ad']:
        raise ValueError('İş adı boş olamaz.')
    with session() as s:
        j = s.get(IsKaydi, is_id)
        if j is None:
            raise ValueError('İş bulunamadı.')
        if 'cari_id' in values and values['cari_id'] != j.cari_id and 'musteri' not in values:
            j.musteri = ''
        for k, v in values.items():
            setattr(j, k, v)
        _fill_customer(j)
        changes = audit.diff(j)
        j.updated_at = simdi()
        s.add(j)
        s.commit()
        s.refresh(j)
    if changes:
        audit.log('duzenle', user=user, entity='is', entity_id=is_id, summary=f'İş güncellendi: {j.no}',
                  changes=changes)
    return j


def set_status(is_id: int, durum: str, user: CurrentUser) -> IsKaydi:
    if durum not in statuses():
        raise ValueError('Geçersiz durum.')
    with session() as s:
        j = s.get(IsKaydi, is_id)
        old = j.durum
        if old == durum:
            return j
        j.durum = durum
        if durum == done_status():
            j.bitis = j.bitis or date.today()
            if j.tur == 'fason_boya' and not j.parca_cikis:
                j.parca_cikis = date.today()
        elif old == done_status():
            j.bitis = None
        j.updated_at = simdi()
        s.add(j)
        s.commit()
        s.refresh(j)
    audit.log('duzenle', user=user, entity='is', entity_id=is_id, summary=f'İş durumu: {old} → {durum}',
              changes={'durum': (old, durum)})
    return j


def step(is_id: int, direction: int, user: CurrentUser) -> IsKaydi:
    """Akışta bir sonraki / önceki adıma geçirir (Beklemede ve İptal'den akışın başına döner)."""
    j = get(is_id)
    steps = flow()
    i = steps.index(j.durum) if j.durum in steps else -1
    target = steps[max(0, min(len(steps) - 1, i + direction))] if i >= 0 else steps[0]
    return set_status(is_id, target, user)


def reorder(durum: str, ids: list[int], user: CurrentUser) -> None:
    """Kanban: bir sütundaki kartların sırası (gerekirse durum değişikliği ile)."""
    for i, is_id in enumerate(ids):
        j = get(is_id)
        if j is None:
            continue
        if j.durum != durum:
            set_status(is_id, durum, user)
        with session() as s:
            row = s.get(IsKaydi, is_id)
            row.sira = i
            s.add(row)
            s.commit()


def delete(is_id: int, user: CurrentUser) -> None:
    if consumptions(is_id):
        raise ValueError('Bu işe stoktan malzeme düşülmüş. Önce malzeme sarflarını geri alın.')
    with session() as s:
        j = s.get(IsKaydi, is_id)
        if j is None:
            return
        for model in (IsIscilik, IsGider, IsNot):
            for r in s.exec(select(model).where(model.is_id == is_id)):
                s.delete(r)
        s.flush()
        s.delete(j)
        s.commit()
    audit.log('sil', user=user, entity='is', entity_id=is_id, summary=f'İş silindi: {j.no} {j.ad}')


# ------------------------------------------------------------------ tekliften iş
def _guess_type(text: str) -> str:
    t = text.casefold()
    for key, words in (('fason_boya', ('boya', 'elektrostatik')), ('yakalama', ('yakalama', 'kapan')),
                       ('kafes', ('kafes',)), ('montaj', ('montaj',))):
        if any(w in t for w in words):
            return key
    return 'demir_dograma'


def from_offer(teklif_id: int, user: CurrentUser) -> IsKaydi:
    """Kabul edilen tekliften iş açar; teklif 'kabul edildi' olarak işaretlenir."""
    from app.modules.teklif import service as teklif
    t = teklif.get(teklif_id)
    if t is None:
        raise ValueError('Teklif bulunamadı.')
    if t.kilitli:
        raise ValueError('Bu teklifin yeni bir revizyonu var; son revizyondan iş açın.')
    existing = for_offer(teklif_id)
    if existing:
        raise ValueError(f'Bu teklif için zaten iş açılmış: {existing.no}')
    kalemler = teklif.items(teklif_id)
    titles = [k.baslik for k in kalemler if k.baslik]
    name = t.konu or ', '.join(titles) or f'Teklif {t.gorunen_no}'
    j = create({'ad': name, 'tur': _guess_type(name + ' ' + ' '.join(k.sablon for k in kalemler)),
                'cari_id': t.cari_id, 'musteri': t.musteri, 'adres': t.adres, 'teklif_id': t.id,
                'tutar': teklif.totals(teklif_id).net,
                'aciklama': f'Teklif {t.gorunen_no} kabulü ile açıldı.'}, user)
    if t.durum != 'kabul':
        teklif.set_status(teklif_id, 'kabul', user)
    return j


def offer_materials(is_id: int) -> list[tuple[str, float]]:
    """Bağlı teklifin kalemlerindeki stok bağlantıları (kod, toplam miktar)."""
    j = get(is_id)
    if not j or not j.teklif_id:
        return []
    from app.modules.teklif import service as teklif
    totals: dict[str, float] = defaultdict(float)
    for k in teklif.items(j.teklif_id):
        for code, qty in k.stok_listesi():
            totals[str(code).strip().upper()] += float(qty or 0)
    return [(c, round(q, 4)) for c, q in totals.items() if q > 0]


# ------------------------------------------------------------------ malzeme sarfı
def add_consumption(is_id: int, malzeme_id: int, depo_id: int, miktar: float, user: CurrentUser,
                    tarih: date | None = None, aciklama: str = '') -> IsSarf:
    """İşe malzeme harcar: stoktan çıkış hareketi oluşturur ve işe bağlar."""
    from app.modules.stok import service as stok
    j = get(is_id)
    if j is None:
        raise ValueError('İş bulunamadı.')
    m = stok.get(malzeme_id)
    if m is None:
        raise ValueError('Malzeme bulunamadı.')
    unit_cost = m.maliyet
    grup = stok.add_movement(tur='cikis', malzeme_id=malzeme_id, depo_id=depo_id, miktar=miktar, user=user,
                             tarih=tarih, belge_no=j.no, cari_id=j.cari_id,
                             aciklama=f'İş {j.no}' + (f': {aciklama}' if aciklama else ''))
    with session() as s:
        row = IsSarf(is_id=is_id, grup=grup, malzeme_id=malzeme_id, depo_id=depo_id, miktar=miktar,
                     birim_maliyet=unit_cost, tarih=tarih or date.today(), aciklama=aciklama.strip())
        s.add(row)
        s.commit()
        s.refresh(row)
    audit.log('ekle', user=user, entity='is', entity_id=is_id,
              summary=f'Malzeme sarfı: {miktar:g} {m.birim} {m.kod} {m.ad}')
    return row


def consume_offer_materials(is_id: int, depo_id: int, user: CurrentUser) -> int:
    """Teklifteki stok bağlantılı malzemeleri tek seferde düşer. Önce tüm miktarları kontrol eder."""
    from app.modules.stok import service as stok
    lines = offer_materials(is_id)
    if not lines:
        raise ValueError('Bağlı teklifte stok kartına bağlı malzeme yok.')
    resolved = []
    for code, qty in lines:
        m = stok.get_by_code(code)
        if m is None:
            raise ValueError(f'{code} kodlu malzeme stokta tanımlı değil.')
        if not settings.get('stok.eksi_stoga_izin', False) and stok.quantity(m.id, depo_id) + 1e-9 < qty:
            raise ValueError(f'{m.kod} {m.ad}: stok yetersiz (mevcut {stok.quantity(m.id, depo_id):g}, '
                             f'gereken {qty:g} {m.birim}).')
        resolved.append((m, qty))
    for m, qty in resolved:
        add_consumption(is_id, m.id, depo_id, qty, user, aciklama='Teklif malzemesi')
    return len(resolved)


def remove_consumption(sarf_id: int, user: CurrentUser) -> None:
    """Sarfı geri alır: stok hareketini siler, malzeme depoya geri döner."""
    from app.modules.stok import service as stok
    with session() as s:
        row = s.get(IsSarf, sarf_id)
    if row is None:
        return
    stok.delete_movement_group(row.grup, user)
    with session() as s:
        r = s.get(IsSarf, sarf_id)
        if r:
            s.delete(r)
            s.commit()
    audit.log('sil', user=user, entity='is', entity_id=row.is_id, summary='Malzeme sarfı geri alındı')


# ------------------------------------------------------------------ işçilik / gider / günlük
def add_labor(is_id: int, personel: str, saat: float, saat_ucreti: float, user: CurrentUser,
              tarih: date | None = None, aciklama: str = '') -> IsIscilik:
    if not saat or saat <= 0:
        raise ValueError('Saat sıfırdan büyük olmalı.')
    if (saat_ucreti or 0) < 0:
        raise ValueError('Saat ücreti negatif olamaz.')
    with session() as s:
        row = IsIscilik(is_id=is_id, personel=(personel or '').strip(), saat=saat, saat_ucreti=saat_ucreti or 0,
                        tarih=tarih or date.today(), aciklama=(aciklama or '').strip())
        s.add(row)
        s.commit()
        s.refresh(row)
    audit.log('ekle', user=user, entity='is', entity_id=is_id, summary=f'İşçilik: {row.personel} {saat:g} saat')
    return row


def add_expense(is_id: int, tur: str, tutar: float, user: CurrentUser, tarih: date | None = None,
                aciklama: str = '') -> IsGider:
    if not tutar or tutar <= 0:
        raise ValueError('Tutar sıfırdan büyük olmalı.')
    with session() as s:
        row = IsGider(is_id=is_id, tur=tur or 'Diğer', tutar=tutar, tarih=tarih or date.today(),
                      aciklama=(aciklama or '').strip())
        s.add(row)
        s.commit()
        s.refresh(row)
    audit.log('ekle', user=user, entity='is', entity_id=is_id, summary=f'Gider: {row.tur} {tutar:g} TL')
    return row


def delete_row(model: type, row_id: int, user: CurrentUser) -> None:
    if model not in (IsIscilik, IsGider, IsNot):
        raise ValueError('Bu kayıt buradan silinemez.')
    with session() as s:
        r = s.get(model, row_id)
        if r is None:
            return
        s.delete(r)
        s.commit()
    audit.log('sil', user=user, entity='is', entity_id=r.is_id, summary=f'{model.__tablename__} kaydı silindi')


def add_note(is_id: int, metin: str, user: CurrentUser) -> IsNot:
    if not (metin or '').strip():
        raise ValueError('Not boş olamaz.')
    with session() as s:
        row = IsNot(is_id=is_id, metin=metin.strip(), kullanici=user.display)
        s.add(row)
        s.commit()
        s.refresh(row)
    return row


# ------------------------------------------------------------------ pano / uyarı
def due_soon(days: int | None = None) -> list[IsKaydi]:
    days = int(settings.get('isler.yaklasan_gun') or 3) if days is None else days
    limit = date.today() + timedelta(days=days)
    return [j for j in list_all() if is_open(j) and j.teslim and date.today() <= j.teslim <= limit]


def late() -> list[IsKaydi]:
    return [j for j in list_all() if is_late(j)]
