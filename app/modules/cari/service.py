"""Cari hesap iş kuralları."""
from __future__ import annotations

from sqlmodel import col, or_, select

from app.core import audit
from app.core.db import session
from app.core.permissions import CurrentUser

from .models import CARI_TURLERI, Cari

FIELDS = ['unvan', 'tur', 'yetkili', 'telefon', 'eposta', 'il', 'ilce', 'adres',
          'vergi_dairesi', 'vergi_no', 'etiketler', 'notlar', 'aktif']


def next_code() -> str:
    with session() as s:
        codes = s.exec(select(Cari.kod).where(col(Cari.kod).like('C%'))).all()
    nums = [int(c[1:]) for c in codes if c[1:].isdigit()]
    return f'C{(max(nums) + 1) if nums else 1:04d}'


def get(cari_id: int) -> Cari | None:
    with session() as s:
        return s.get(Cari, cari_id)


def list_all(include_passive: bool = True) -> list[Cari]:
    with session() as s:
        q = select(Cari).order_by(Cari.unvan)
        if not include_passive:
            q = q.where(Cari.aktif == True)  # noqa: E712
        return list(s.exec(q))


def options(tur: str | None = None) -> dict[int, str]:
    """Seçim kutuları için {id: 'unvan (kod)'}; tur='musteri' müşteri + ikisi'ni getirir."""
    result = {}
    for c in list_all(include_passive=False):
        if tur and c.tur not in (tur, 'ikisi'):
            continue
        result[c.id] = f'{c.unvan} ({c.kod})'
    return result


def save(data: dict, user: CurrentUser, cari_id: int | None = None) -> Cari:
    unvan = (data.get('unvan') or '').strip()
    if not unvan:
        raise ValueError('Unvan boş olamaz.')
    if data.get('tur', 'musteri') not in CARI_TURLERI:
        raise ValueError('Geçersiz cari türü.')
    vergi_no = (data.get('vergi_no') or '').strip()
    with session() as s:
        if vergi_no:
            clash = s.exec(select(Cari).where(Cari.vergi_no == vergi_no, Cari.id != cari_id)).first()
            if clash:
                raise ValueError(f'Bu vergi numarası başka bir caride kayıtlı: {clash.unvan}')
        cari = s.get(Cari, cari_id) if cari_id else Cari(kod=data.get('kod') or next_code(), unvan=unvan)
        if cari is None:
            raise ValueError('Cari bulunamadı.')
        for f in FIELDS:
            if f in data:
                value = data[f]
                setattr(cari, f, value.strip() if isinstance(value, str) else value)
        changes = audit.diff(cari) if cari_id else {}
        s.add(cari)
        s.commit()
        s.refresh(cari)
    if cari_id and changes:
        audit.log('duzenle', user=user, entity='cari', entity_id=cari.id,
                  summary=f'Cari güncellendi: {cari.unvan}', changes=changes)
    elif not cari_id:
        audit.log('ekle', user=user, entity='cari', entity_id=cari.id, summary=f'Cari eklendi: {cari.unvan}')
    return cari


def search(text: str, limit: int = 10) -> list[Cari]:
    like = f'%{text}%'
    with session() as s:
        q = select(Cari).where(or_(col(Cari.unvan).like(like), col(Cari.kod).like(like),
                                   col(Cari.vergi_no).like(like), col(Cari.telefon).like(like),
                                   col(Cari.yetkili).like(like)))
        return list(s.exec(q.limit(limit)))
