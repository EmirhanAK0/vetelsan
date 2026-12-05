"""Anahtar-değer ayarları (JSON olarak saklanır)."""
from __future__ import annotations

import json
from typing import Any

from . import audit
from .db import session
from .models import Setting

DEFAULTS: dict[str, Any] = {
    # Firma kimliği (şimdilik PROF COMPANY; Ayarlar'dan değiştirilebilir)
    'firma.unvan': 'PROF COMPANY',
    'firma.kisa_ad': 'PROF',
    'firma.adres': 'Çarmuzu, Boncok Sokak No : 14 1/B, 44070 Yeşilyurt/Malatya',
    'firma.telefon': '',
    'firma.eposta': '',
    'firma.vergi_dairesi': '',
    'firma.vergi_no': '',
    'firma.logo': '',  # UPLOAD_DIR'e göre göreli yol
    'firma.renk': '#F5C400',
    'teklif.sayfa_basligi': 'DETAYLI FİYAT TEKLİFİ',
    # Sistem
    'sistem.oturum_suresi_saat': 10,
    'sistem.yedek_sayisi': 14,
    'sistem.otomatik_yedek': True,
    'sistem.kapali_moduller': [],
}


def get(key: str, default: Any = None) -> Any:
    with session() as s:
        row = s.get(Setting, key)
    if row is None:
        return DEFAULTS.get(key, default)
    return json.loads(row.value)


def set(key: str, value: Any, user: Any = None) -> None:  # noqa: A001
    old = get(key)
    if old == value:
        return
    with session() as s:
        row = s.get(Setting, key) or Setting(key=key)
        row.value = json.dumps(value, ensure_ascii=False)
        s.add(row)
        s.commit()
    audit.log('duzenle', user=user, entity='ayar', entity_id=key,
              summary=f'Ayar değişti: {key}', changes={key: [old, value]})
