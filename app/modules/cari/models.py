from __future__ import annotations

from datetime import datetime

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from app.core.models import simdi

CARI_TURLERI = {'musteri': 'Müşteri', 'tedarikci': 'Tedarikçi', 'ikisi': 'Müşteri + Tedarikçi'}


class Cari(SQLModel, table=True):
    __tablename__ = 'cari'

    id: int | None = Field(default=None, primary_key=True)
    kod: str = Field(unique=True, index=True)
    unvan: str = Field(index=True)
    tur: str = 'musteri'
    yetkili: str = ''
    telefon: str = ''
    eposta: str = ''
    il: str = ''
    ilce: str = ''
    adres: str = ''
    vergi_dairesi: str = ''
    vergi_no: str = Field(default='', index=True)
    etiketler: str = ''  # virgülle ayrılmış
    notlar: str = ''
    aktif: bool = True
    created_at: NaiveDatetime = Field(default_factory=simdi)

    @property
    def tam_adres(self) -> str:
        yer = ' / '.join(p for p in (self.ilce, self.il) if p)
        return ', '.join(p for p in (self.adres, yer) if p)


__all__ = ['Cari', 'CARI_TURLERI', 'datetime']
