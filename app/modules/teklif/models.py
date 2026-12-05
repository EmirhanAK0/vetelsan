from __future__ import annotations

import json
from datetime import date

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from app.core.models import simdi

DURUMLAR = {
    'taslak': 'Taslak', 'gonderildi': 'Gönderildi', 'kabul': 'Kabul edildi', 'red': 'Reddedildi',
    'suresi_doldu': 'Süresi doldu', 'revize': 'Revize edildi',
}
KDV_MODLARI = {'arti': '+KDV', 'dahil': 'KDV Dahil', 'yok': 'Yok'}


class Teklif(SQLModel, table=True):
    __tablename__ = 'teklif'

    id: int | None = Field(default=None, primary_key=True)
    no: str = Field(index=True)
    rev: int = 0
    kok_id: int | None = Field(default=None, index=True)  # revizyonların ilk teklifi
    tarih: date = Field(default_factory=date.today)
    cari_id: int | None = Field(default=None, foreign_key='cari.id', index=True)
    musteri: str = ''
    adres: str = ''
    konu: str = ''
    durum: str = Field(default='taslak', index=True)
    gecerlilik_gun: int = 15
    ozet_sayfasi: bool = True
    ic_not: str = ''
    hazirlayan: str = ''
    created_at: NaiveDatetime = Field(default_factory=simdi)
    updated_at: NaiveDatetime = Field(default_factory=simdi)

    @property
    def gorunen_no(self) -> str:
        return self.no if not self.rev else f'{self.no}-R{self.rev}'

    @property
    def kilitli(self) -> bool:
        return self.durum == 'revize'


class TeklifKalem(SQLModel, table=True):
    __tablename__ = 'teklif_kalem'

    id: int | None = Field(default=None, primary_key=True)
    teklif_id: int = Field(foreign_key='teklif.id', index=True)
    sira: int = 0
    baslik: str = ''
    sablon: str = ''
    olcu: str = ''
    kapsam: str = ''  # editör HTML'i; her satır bir madde
    malzeme: str = ''
    teslimat: str = ''
    fiyat_etiketi: str = 'İmalat & İşçilik'
    tutar: float = 0
    kdv_mod: str = 'arti'
    kdv_orani: int = 20
    notlar: str = ''
    gorsel: str = ''  # dosyalar klasörüne göre göreli yol
    stok_kalemleri: str = '[]'  # JSON [[stok kodu, miktar], ...]
    maliyet_elle: float | None = None  # doluysa otomatik maliyet yerine kullanılır

    def stok_listesi(self) -> list[list]:
        try:
            return json.loads(self.stok_kalemleri or '[]')
        except ValueError:
            return []

    def tutarlar(self) -> tuple[float, float, float]:
        """(KDV hariç, KDV, KDV dahil)"""
        oran = (self.kdv_orani or 0) / 100
        tutar = self.tutar or 0
        if self.kdv_mod == 'dahil':
            net = tutar / (1 + oran) if oran else tutar
            return round(net, 2), round(tutar - net, 2), round(tutar, 2)
        if self.kdv_mod == 'yok':
            return round(tutar, 2), 0.0, round(tutar, 2)
        return round(tutar, 2), round(tutar * oran, 2), round(tutar * (1 + oran), 2)
