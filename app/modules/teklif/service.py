"""Teklif iş kuralları: numaralama, kalemler, şablon uygulama, revizyon, kopya, maliyet."""
from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import date

from sqlmodel import col, or_, select

from app.core import audit, settings
from app.core.db import session
from app.core.models import simdi
from app.core.permissions import CurrentUser

from . import sablon
from .models import DURUMLAR, Teklif, TeklifKalem

settings.DEFAULTS.update({
    'teklif.baslangic_no': 355,
    'teklif.sablonlar': sablon.DEFAULT_TEMPLATES,
    'teklif.varsayilan_teslimat': 'Sipariş onayından itibaren 15 iş günü',
    'teklif.gecerlilik_gun': 15,
    'teklif.kdv_orani': 20,
    'teklif.ozet_sayfasi': True,
})

TEKLIF_FIELDS = ['tarih', 'cari_id', 'musteri', 'adres', 'konu', 'gecerlilik_gun', 'ozet_sayfasi', 'ic_not']
KALEM_FIELDS = ['baslik', 'sablon', 'olcu', 'kapsam', 'malzeme', 'teslimat', 'fiyat_etiketi', 'tutar',
                'kdv_mod', 'kdv_orani', 'notlar', 'gorsel', 'stok_kalemleri', 'maliyet_elle']


# ------------------------------------------------------------------ yardımcılar
def lines_to_html(lines: list[str]) -> str:
    return ''.join(f'<div>{html.escape(line)}</div>' for line in lines if line is not None)


def templates() -> list[sablon.Sablon]:
    return sablon.parse(settings.get('teklif.sablonlar') or '')


def next_no() -> str:
    with session() as s:
        nos = s.exec(select(Teklif.no)).all()
    nums = [int(n) for n in nos if n.isdigit()]
    start = int(settings.get('teklif.baslangic_no') or 1)
    return f'{max([start - 1] + nums) + 1:05d}'


# ------------------------------------------------------------------ okuma
def get(teklif_id: int) -> Teklif | None:
    with session() as s:
        return s.get(Teklif, teklif_id)


def items(teklif_id: int) -> list[TeklifKalem]:
    with session() as s:
        return list(s.exec(select(TeklifKalem).where(TeklifKalem.teklif_id == teklif_id)
                           .order_by(TeklifKalem.sira, TeklifKalem.id)))


def list_all(cari_id: int | None = None) -> list[Teklif]:
    with session() as s:
        q = select(Teklif).order_by(col(Teklif.tarih).desc(), col(Teklif.no).desc(), col(Teklif.rev).desc())
        if cari_id:
            q = q.where(Teklif.cari_id == cari_id)
        return list(s.exec(q))


def revisions(teklif: Teklif) -> list[Teklif]:
    root = teklif.kok_id or teklif.id
    with session() as s:
        return list(s.exec(select(Teklif).where(or_(Teklif.id == root, Teklif.kok_id == root))
                           .order_by(Teklif.rev)))


@dataclass
class Toplam:
    net: float
    kdv: float
    genel: float
    maliyet: float

    @property
    def kar(self) -> float:
        return round(self.net - self.maliyet, 2)

    @property
    def marj(self) -> float | None:
        return round(self.kar / self.net * 100, 1) if self.net else None


def item_cost(k: TeklifKalem) -> float:
    if k.maliyet_elle is not None:
        return k.maliyet_elle
    from app.modules.stok import service as stok  # stok modülü yoksa maliyet 0
    total = 0.0
    for code, qty in k.stok_listesi():
        m = stok.get_by_code(code)
        if m is None:
            continue
        unit = m.maliyet
        if not m.ortalama_maliyet and stok.recipe(m.id):
            unit = stok.recipe_cost(m.id) or unit
        total += unit * float(qty or 0)
    return round(total, 2)


def totals(teklif_id: int) -> Toplam:
    net = kdv = genel = cost = 0.0
    for k in items(teklif_id):
        n, v, g = k.tutarlar()
        net, kdv, genel = net + n, kdv + v, genel + g
        cost += item_cost(k)
    return Toplam(round(net, 2), round(kdv, 2), round(genel, 2), round(cost, 2))


def totals_by_id() -> dict[int, tuple[float, float, float]]:
    """Liste ekranı için tüm tekliflerin (net, kdv, genel) toplamları."""
    result: dict[int, list[float]] = {}
    with session() as s:
        for k in s.exec(select(TeklifKalem)):
            n, v, g = k.tutarlar()
            acc = result.setdefault(k.teklif_id, [0.0, 0.0, 0.0])
            acc[0] += n
            acc[1] += v
            acc[2] += g
    return {tid: (round(a[0], 2), round(a[1], 2), round(a[2], 2)) for tid, a in result.items()}


def search(text: str, limit: int = 10) -> list[Teklif]:
    like = f'%{text}%'
    with session() as s:
        q = select(Teklif).where(or_(col(Teklif.no).like(like), col(Teklif.musteri).like(like),
                                     col(Teklif.konu).like(like)))
        return list(s.exec(q.order_by(col(Teklif.id).desc()).limit(limit)))


# ------------------------------------------------------------------ yazma
def _check_editable(t: Teklif) -> None:
    if t.kilitli:
        raise ValueError('Bu teklifin yeni bir revizyonu var; eski revizyon değiştirilemez.')


def create(user: CurrentUser, cari_id: int | None = None) -> Teklif:
    musteri = adres = ''
    if cari_id:
        from app.modules.cari import service as cari
        c = cari.get(cari_id)
        if c:
            musteri, adres = c.unvan, c.tam_adres
    with session() as s:
        t = Teklif(no=next_no(), cari_id=cari_id, musteri=musteri, adres=adres, hazirlayan=user.display,
                   gecerlilik_gun=int(settings.get('teklif.gecerlilik_gun') or 15),
                   ozet_sayfasi=bool(settings.get('teklif.ozet_sayfasi')))
        s.add(t)
        s.commit()
        s.refresh(t)
    add_item(t.id, user)
    audit.log('ekle', user=user, entity='teklif', entity_id=t.id, summary=f'Teklif oluşturuldu: {t.no}')
    return t


def update(teklif_id: int, data: dict, user: CurrentUser) -> Teklif:
    with session() as s:
        t = s.get(Teklif, teklif_id)
        if t is None:
            raise ValueError('Teklif bulunamadı.')
        _check_editable(t)
        for f in TEKLIF_FIELDS:
            if f in data:
                setattr(t, f, data[f])
        changes = audit.diff(t)
        if changes:
            t.updated_at = simdi()
            s.add(t)
            s.commit()
            s.refresh(t)
    if changes:
        audit.log('duzenle', user=user, entity='teklif', entity_id=teklif_id,
                  summary=f'Teklif güncellendi: {t.gorunen_no}',
                  changes={k: v for k, v in changes.items() if k not in ('ic_not',)})
    return t


def add_item(teklif_id: int, user: CurrentUser, sablon_adi: str | None = None) -> TeklifKalem:
    with session() as s:
        t = s.get(Teklif, teklif_id)
        _check_editable(t)
        count = len(s.exec(select(TeklifKalem.id).where(TeklifKalem.teklif_id == teklif_id)).all())
        k = TeklifKalem(teklif_id=teklif_id, sira=count,
                        teslimat=settings.get('teklif.varsayilan_teslimat') or '',
                        kdv_orani=int(settings.get('teklif.kdv_orani') or 20))
        s.add(k)
        s.commit()
        s.refresh(k)
    if sablon_adi:
        k = apply_template(k.id, sablon_adi, user)
    return k


def update_item(kalem_id: int, data: dict, user: CurrentUser) -> TeklifKalem:
    with session() as s:
        k = s.get(TeklifKalem, kalem_id)
        if k is None:
            raise ValueError('Kalem bulunamadı.')
        _check_editable(s.get(Teklif, k.teklif_id))
        for f in KALEM_FIELDS:
            if f in data:
                value = data[f]
                if f == 'tutar':
                    value = float(value or 0)
                    if value < 0:
                        raise ValueError('Tutar negatif olamaz.')
                if f == 'stok_kalemleri' and not isinstance(value, str):
                    value = json.dumps(value, ensure_ascii=False)
                setattr(k, f, value)
        if audit.diff(k):
            t = s.get(Teklif, k.teklif_id)
            t.updated_at = simdi()
            s.add(t)
            s.add(k)
            s.commit()
            s.refresh(k)
    return k


def apply_template(kalem_id: int, sablon_adi: str, user: CurrentUser) -> TeklifKalem:
    """Şablonu kalemin ölçüsüne göre hesaplayıp kapsam/malzeme/not/fiyat etiketi/teslimat alanlarını doldurur."""
    tpl = sablon.find(templates(), sablon_adi)
    if tpl is None:
        raise ValueError(f'Şablon bulunamadı: {sablon_adi}')
    with session() as s:
        k = s.get(TeklifKalem, kalem_id)
    result = sablon.uygula(tpl, k.olcu)
    data = {
        'sablon': tpl.baslik,
        'baslik': k.baslik or tpl.baslik.upper(),
        'kapsam': lines_to_html(result.kapsam),
        'malzeme': lines_to_html(result.malzeme),
        'notlar': lines_to_html(result.notlar),
        'stok_kalemleri': [[c, q] for c, q in result.stok],
    }
    if result.fiyat:
        data['fiyat_etiketi'] = result.fiyat
    if result.teslimat:
        data['teslimat'] = result.teslimat
    return update_item(kalem_id, data, user)


def delete_item(kalem_id: int, user: CurrentUser) -> None:
    with session() as s:
        k = s.get(TeklifKalem, kalem_id)
        if k is None:
            return
        _check_editable(s.get(Teklif, k.teklif_id))
        s.delete(k)
        s.commit()
    _renumber(k.teklif_id)
    audit.log('duzenle', user=user, entity='teklif', entity_id=k.teklif_id, summary=f'Kalem silindi: {k.baslik}')


def move_item(kalem_id: int, direction: int) -> None:
    with session() as s:
        k = s.get(TeklifKalem, kalem_id)
        _check_editable(s.get(Teklif, k.teklif_id))
    ordered = items(k.teklif_id)
    idx = next(i for i, x in enumerate(ordered) if x.id == kalem_id)
    j = idx + direction
    if 0 <= j < len(ordered):
        ordered[idx], ordered[j] = ordered[j], ordered[idx]
        _renumber(k.teklif_id, [x.id for x in ordered])


def _renumber(teklif_id: int, order: list[int] | None = None) -> None:
    order = order or [x.id for x in items(teklif_id)]
    with session() as s:
        for i, kid in enumerate(order):
            k = s.get(TeklifKalem, kid)
            k.sira = i
            s.add(k)
        s.commit()


def set_status(teklif_id: int, durum: str, user: CurrentUser) -> None:
    if durum not in DURUMLAR or durum == 'revize':
        raise ValueError('Geçersiz durum.')
    with session() as s:
        t = s.get(Teklif, teklif_id)
        _check_editable(t)
        old = t.durum
        t.durum = durum
        t.updated_at = simdi()
        s.add(t)
        s.commit()
    audit.log('duzenle', user=user, entity='teklif', entity_id=teklif_id,
              summary=f'Teklif durumu: {DURUMLAR[durum]}', changes={'durum': (old, durum)})


def _clone(src: Teklif, *, no: str, rev: int, kok_id: int | None, user: CurrentUser) -> Teklif:
    with session() as s:
        t = Teklif(no=no, rev=rev, kok_id=kok_id, tarih=date.today(), cari_id=src.cari_id, musteri=src.musteri,
                   adres=src.adres, konu=src.konu, gecerlilik_gun=src.gecerlilik_gun,
                   ozet_sayfasi=src.ozet_sayfasi, ic_not=src.ic_not, hazirlayan=user.display)
        s.add(t)
        s.commit()
        s.refresh(t)
        for k in items(src.id):
            data = k.model_dump(exclude={'id', 'teklif_id'})
            s.add(TeklifKalem(teklif_id=t.id, **data))
        s.commit()
    return t


def create_revision(teklif_id: int, user: CurrentUser) -> Teklif:
    src = get(teklif_id)
    if src is None:
        raise ValueError('Teklif bulunamadı.')
    _check_editable(src)
    root = src.kok_id or src.id
    last_rev = max(t.rev for t in revisions(src))
    new = _clone(src, no=src.no, rev=last_rev + 1, kok_id=root, user=user)
    with session() as s:
        old = s.get(Teklif, teklif_id)
        old.durum = 'revize'
        s.add(old)
        s.commit()
    audit.log('ekle', user=user, entity='teklif', entity_id=new.id,
              summary=f'Revizyon oluşturuldu: {new.gorunen_no} (önceki: {src.gorunen_no})')
    return new


def copy(teklif_id: int, user: CurrentUser) -> Teklif:
    src = get(teklif_id)
    if src is None:
        raise ValueError('Teklif bulunamadı.')
    new = _clone(src, no=next_no(), rev=0, kok_id=None, user=user)
    audit.log('ekle', user=user, entity='teklif', entity_id=new.id,
              summary=f'Teklif kopyalandı: {src.gorunen_no} → {new.no}')
    return new


def delete(teklif_id: int, user: CurrentUser) -> None:
    with session() as s:
        t = s.get(Teklif, teklif_id)
        if t is None:
            return
        if t.durum not in ('taslak',):
            raise ValueError('Yalnız taslak teklifler silinebilir.')
        for k in s.exec(select(TeklifKalem).where(TeklifKalem.teklif_id == teklif_id)):
            s.delete(k)
        s.flush()  # önce kalemler (yabancı anahtar)
        s.delete(t)
        s.commit()
        if t.kok_id:  # silinen revizyonsa bir önceki revizyonu tekrar düzenlenebilir yap
            prev = s.exec(select(Teklif).where(or_(Teklif.id == t.kok_id, Teklif.kok_id == t.kok_id))
                          .order_by(col(Teklif.rev).desc())).first()
            if prev and prev.durum == 'revize':
                prev.durum = 'taslak'
                s.add(prev)
                s.commit()
    audit.log('sil', user=user, entity='teklif', entity_id=teklif_id, summary=f'Teklif silindi: {t.gorunen_no}')
