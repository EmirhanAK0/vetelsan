from __future__ import annotations

from datetime import date

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from app.core.models import simdi

KATEGORI_TIPLERI = {
    'hammadde': 'Hammadde', 'boya': 'Boya', 'sarf': 'Sarf', 'aksesuar': 'Aksesuar',
    'yari_mamul': 'Yarı mamul', 'mamul': 'Mamul', 'diger': 'Diğer',
}

# miktar işareti: + depoya giriş, - depodan çıkış
HAREKET_TURLERI = {
    'acilis': 'Açılış stoğu',
    'giris': 'Giriş (satın alma)',
    'iade': 'İade (giriş)',
    'cikis': 'Çıkış (sarf / satış)',
    'fire': 'Fire',
    'transfer': 'Depolar arası transfer',
    'sayim': 'Sayım düzeltmesi',
    'uretim_giris': 'Üretimden giriş',
    'uretim_cikis': 'Üretime sarf',
}
GIRIS_TURLERI = {'acilis', 'giris', 'iade'}
CIKIS_TURLERI = {'cikis', 'fire'}


class StokKategori(SQLModel, table=True):
    __tablename__ = 'stok_kategori'

    id: int | None = Field(default=None, primary_key=True)
    ad: str
    tip: str = 'diger'
    ust_id: int | None = Field(default=None, foreign_key='stok_kategori.id')
    sira: int = 0


class Depo(SQLModel, table=True):
    __tablename__ = 'depo'

    id: int | None = Field(default=None, primary_key=True)
    ad: str = Field(unique=True)
    aciklama: str = ''
    aktif: bool = True
    sira: int = 0


class Malzeme(SQLModel, table=True):
    __tablename__ = 'malzeme'

    id: int | None = Field(default=None, primary_key=True)
    kod: str = Field(unique=True, index=True)
    ad: str = Field(index=True)
    kategori_id: int | None = Field(default=None, foreign_key='stok_kategori.id')
    birim: str = 'Adet'
    marka: str = ''
    ral: str = ''  # toz boya renk kodu
    barkod: str = ''
    alis_fiyati: float = 0
    satis_fiyati: float = 0
    kdv: int = 20
    min_stok: float = 0
    raf: str = ''
    notlar: str = ''
    aktif: bool = True
    ortalama_maliyet: float = 0
    created_at: NaiveDatetime = Field(default_factory=simdi)

    @property
    def maliyet(self) -> float:
        """Hesaplamalarda kullanılan birim maliyet: ortalama maliyet yoksa alış fiyatı."""
        return self.ortalama_maliyet or self.alis_fiyati or 0


class StokHareket(SQLModel, table=True):
    __tablename__ = 'stok_hareket'

    id: int | None = Field(default=None, primary_key=True)
    tarih: date = Field(default_factory=date.today, index=True)
    tur: str = Field(index=True)
    malzeme_id: int = Field(foreign_key='malzeme.id', index=True)
    depo_id: int = Field(foreign_key='depo.id', index=True)
    miktar: float  # işaretli
    birim_maliyet: float = 0
    belge_no: str = ''
    cari_id: int | None = Field(default=None, foreign_key='cari.id')
    aciklama: str = ''
    grup: str = Field(default='', index=True)  # transfer / üretim bağlantısı
    kullanici: str = ''
    created_at: NaiveDatetime = Field(default_factory=simdi)


class ReceteSatir(SQLModel, table=True):
    """Ürün ağacı: bir mamulün bir biriminde kullanılan bileşen miktarı."""
    __tablename__ = 'recete_satir'

    id: int | None = Field(default=None, primary_key=True)
    mamul_id: int = Field(foreign_key='malzeme.id', index=True)
    bilesen_id: int = Field(foreign_key='malzeme.id')
    miktar: float
    aciklama: str = ''
