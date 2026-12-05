from __future__ import annotations

from datetime import date

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from app.core.models import simdi

IS_TURLERI = {
    'kafes': 'Kafes üretimi',
    'yakalama': 'Yakalama ekipmanı',
    'fason_boya': 'Elektrostatik boya (fason)',
    'demir_dograma': 'Demir doğrama',
    'montaj': 'Montaj',
    'diger': 'Diğer',
}
ONCELIKLER = {'dusuk': 'Düşük', 'normal': 'Normal', 'yuksek': 'Yüksek', 'acil': 'Acil'}
BEKLEMEDE = 'Beklemede'
IPTAL = 'İptal'
GIDER_TURLERI = ['Yol / Yakıt', 'Konaklama', 'Taşeron', 'Nakliye', 'Yemek', 'Diğer']


class IsKaydi(SQLModel, table=True):
    __tablename__ = 'is_kaydi'

    id: int | None = Field(default=None, primary_key=True)
    no: str = Field(unique=True, index=True)
    ad: str = ''
    tur: str = Field(default='diger', index=True)
    durum: str = Field(default='Sipariş alındı', index=True)
    oncelik: str = 'normal'
    cari_id: int | None = Field(default=None, foreign_key='cari.id', index=True)
    musteri: str = ''
    adres: str = ''
    teklif_id: int | None = Field(default=None, foreign_key='teklif.id', index=True)
    tutar: float = 0  # satış tutarı, KDV hariç
    baslangic: date | None = None
    teslim: date | None = None  # planlanan teslim
    bitis: date | None = None  # gerçek teslim
    sorumlu: str = ''
    aciklama: str = ''
    # Fason boya işleri
    parca_adedi: float = 0
    boya_m2: float = 0
    ral: str = ''
    parca_giris: date | None = None
    parca_cikis: date | None = None
    sira: int = 0  # kanban içi sıra
    created_at: NaiveDatetime = Field(default_factory=simdi)
    updated_at: NaiveDatetime = Field(default_factory=simdi)


class IsSarf(SQLModel, table=True):
    """İşe harcanan malzeme; stok çıkış hareketine (grup) bağlıdır."""
    __tablename__ = 'is_sarf'

    id: int | None = Field(default=None, primary_key=True)
    is_id: int = Field(foreign_key='is_kaydi.id', index=True)
    grup: str = Field(index=True)
    malzeme_id: int = Field(foreign_key='malzeme.id')
    depo_id: int = Field(foreign_key='depo.id')
    miktar: float
    birim_maliyet: float = 0
    tarih: date = Field(default_factory=date.today)
    aciklama: str = ''


class IsIscilik(SQLModel, table=True):
    __tablename__ = 'is_iscilik'

    id: int | None = Field(default=None, primary_key=True)
    is_id: int = Field(foreign_key='is_kaydi.id', index=True)
    tarih: date = Field(default_factory=date.today)
    personel: str = ''
    saat: float = 0
    saat_ucreti: float = 0
    aciklama: str = ''


class IsGider(SQLModel, table=True):
    __tablename__ = 'is_gider'

    id: int | None = Field(default=None, primary_key=True)
    is_id: int = Field(foreign_key='is_kaydi.id', index=True)
    tarih: date = Field(default_factory=date.today)
    tur: str = 'Diğer'
    tutar: float = 0
    aciklama: str = ''


class IsNot(SQLModel, table=True):
    """İş günlüğü."""
    __tablename__ = 'is_not'

    id: int | None = Field(default=None, primary_key=True)
    is_id: int = Field(foreign_key='is_kaydi.id', index=True)
    at: NaiveDatetime = Field(default_factory=simdi)
    kullanici: str = ''
    metin: str = ''
