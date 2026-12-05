"""Yetki tanımları ve varsayılan roller."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import registry

ALL = '*'


@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str
    full_name: str
    role_name: str
    perms: frozenset[str] = field(default_factory=frozenset)

    @property
    def is_admin(self) -> bool:
        return ALL in self.perms

    def can(self, perm: str | None) -> bool:
        if not perm:
            return True
        return self.is_admin or perm in self.perms

    def can_module(self, module_id: str, action: str = 'goruntule') -> bool:
        return self.can(f'{module_id}.{action}')

    @property
    def display(self) -> str:
        return self.full_name or self.username


def all_permissions() -> list[tuple[registry.Module, str, str]]:
    """(modül, yetki anahtarı, etiket) listesi."""
    result = []
    for m in registry.modules():
        for action, label in m.actions.items():
            result.append((m, m.perm(action), label))
    return result


def _p(module_id: str, *actions: str) -> list[str]:
    return [f'{module_id}.{a}' for a in actions]


_RW = ('goruntule', 'ekle', 'duzenle', 'disa_aktar')

DEFAULT_ROLES: list[dict] = [
    {'name': 'Yönetici', 'description': 'Tüm yetkiler', 'perms': [ALL], 'is_system': True},
    {'name': 'Muhasebe', 'description': 'Fatura, ödeme, ciro, cari; stok görüntüleme',
     'perms': _p('pano', 'goruntule') + _p('cari', *_RW) + _p('fatura', *_RW, 'sil')
     + _p('finans', *_RW, 'sil') + _p('stok', 'goruntule') + _p('teklif', 'goruntule')
     + _p('isler', 'goruntule') + _p('dokuman', 'goruntule', 'ekle')},
    {'name': 'Depo / Satın alma', 'description': 'Stok, sayım, tedarikçi',
     'perms': _p('pano', 'goruntule') + _p('stok', *_RW) + _p('cari', 'goruntule', 'ekle')
     + _p('isler', 'goruntule') + _p('dokuman', 'goruntule', 'ekle')},
    {'name': 'Satış / Proje', 'description': 'Müşteri, teklif, işler, dokümanlar',
     'perms': _p('pano', 'goruntule') + _p('cari', *_RW) + _p('teklif', *_RW, 'sil')
     + _p('isler', *_RW) + _p('stok', 'goruntule') + _p('dokuman', 'goruntule', 'ekle')},
    {'name': 'Puantaj / İK sorumlusu', 'description': 'Personel giriş-çıkış ve izin kayıtları',
     'perms': _p('pano', 'goruntule') + _p('personel', *_RW)},
]
