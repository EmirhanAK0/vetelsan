"""Türkçe biçimlendirme yardımcıları."""
from __future__ import annotations

from datetime import date, datetime


def sayi(value: float | int | None, ondalik: int = 2) -> str:
    if value is None:
        return ''
    text = f'{value:,.{ondalik}f}'
    return text.replace(',', '_').replace('.', ',').replace('_', '.')


def para(value: float | int | None) -> str:
    return '' if value is None else f'{sayi(value)} ₺'


def tarih(value: date | datetime | None) -> str:
    return value.strftime('%d.%m.%Y') if value else ''


def tarih_saat(value: datetime | None) -> str:
    return value.strftime('%d.%m.%Y %H:%M') if value else ''


def boyut(n_bytes: int) -> str:
    size = float(n_bytes)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024 or unit == 'GB':
            return f'{sayi(size, 0 if unit == "B" else 1)} {unit}'
        size /= 1024
    return ''
