"""Modül kayıt sistemi.

Her modül `app/modules/<ad>/__init__.py` içinde `MODULE = Module(...)` tanımlar.
Varsa `models.py` (tablolar) ve `pages.py` (`register()` fonksiyonu ile sayfalar) otomatik yüklenir.
Yeni modül eklemek için çekirdeğe dokunmak gerekmez: klasörü eklemek yeterlidir.
"""
from __future__ import annotations

import importlib
import importlib.util
import logging
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

# Menü grupları ve sırası
GROUPS: list[tuple[str, str]] = [
    ('Genel', 'dashboard'),
    ('Satış', 'request_quote'),
    ('Operasyon', 'precision_manufacturing'),
    ('Finans', 'account_balance'),
    ('İnsan Kaynakları', 'badge'),
    ('Sistem', 'settings'),
]

STANDARD_ACTIONS: dict[str, str] = {
    'goruntule': 'Görüntüle',
    'ekle': 'Ekle',
    'duzenle': 'Düzenle',
    'sil': 'Sil',
    'disa_aktar': 'Dışa aktar',
}


@dataclass
class MenuItem:
    label: str
    path: str
    icon: str = 'chevron_right'
    permission: str | None = None  # None → modülün 'goruntule' yetkisi


@dataclass
class SearchResult:
    title: str
    subtitle: str
    path: str
    icon: str = 'search'


@dataclass
class Notice:
    text: str
    path: str = '/'
    level: str = 'warning'  # info | warning | negative


@dataclass
class Module:
    id: str
    name: str
    icon: str
    group: str
    order: int = 100
    description: str = ''
    features: list[str] = field(default_factory=list)
    actions: dict[str, str] = field(default_factory=lambda: dict(STANDARD_ACTIONS))
    menu: list[MenuItem] = field(default_factory=list)
    planned_phase: int | None = None  # dolu ise henüz geliştirilmedi (yer tutucu)
    core: bool = False  # çekirdek modüller kapatılamaz
    dashboard_cards: list[Callable[[Any], None]] = field(default_factory=list)
    search: Callable[[str, Any], list[SearchResult]] | None = None
    notifications: Callable[[Any], list[Notice]] | None = None
    register_pages: Callable[[], None] | None = None
    seed: Callable[[], None] | None = None  # ilk açılışta varsayılan kayıtlar
    # Başka modüllerin ekranlarına katkı: {'cari.detay': [(sekme adı, render(user, cari_id))]}
    extensions: dict[str, list[tuple[str, Callable]]] = field(default_factory=dict)

    def perm(self, action: str = 'goruntule') -> str:
        return f'{self.id}.{action}'

    @property
    def is_placeholder(self) -> bool:
        return self.planned_phase is not None

    @property
    def home(self) -> str:
        return self.menu[0].path if self.menu else f'/{self.id}'


_modules: dict[str, Module] = {}


def register(module: Module) -> Module:
    if module.id in _modules:
        raise ValueError(f'Modül iki kez kaydedildi: {module.id}')
    if module.group not in dict(GROUPS):
        raise ValueError(f'Bilinmeyen menü grubu: {module.group}')
    if not module.menu:
        module.menu = [MenuItem(module.name, f'/{module.id}', module.icon)]
    _modules[module.id] = module
    return module


def modules() -> list[Module]:
    order = {g: i for i, (g, _) in enumerate(GROUPS)}
    return sorted(_modules.values(), key=lambda m: (order[m.group], m.order, m.name))


def get(module_id: str) -> Module | None:
    return _modules.get(module_id)


def is_enabled(module_id: str) -> bool:
    from . import settings  # döngüsel içe aktarmayı önlemek için
    mod = _modules.get(module_id)
    if mod is None:
        return False
    return mod.core or module_id not in (settings.get('sistem.kapali_moduller') or [])


def enabled_modules() -> list[Module]:
    return [m for m in modules() if is_enabled(m.id)]


def extensions(point: str, user=None) -> list[tuple[Module, str, Callable]]:  # noqa: ANN001
    """Açık (ve kullanıcının görebildiği) modüllerin belirli bir noktaya katkıları."""
    result = []
    for m in enabled_modules():
        if user is not None and not user.can(m.perm()):
            continue
        for label, fn in m.extensions.get(point, []):
            result.append((m, label, fn))
    return result


def discover(package: str = 'app.modules') -> None:
    """`app.modules` altındaki tüm modülleri bulur, tablolarını ve sayfalarını yükler."""
    pkg = importlib.import_module(package)
    for info in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda i: i.name):
        if not info.ispkg or info.name.startswith('_'):
            continue
        name = f'{package}.{info.name}'
        mod = importlib.import_module(name)
        module: Module | None = getattr(mod, 'MODULE', None)
        if module is None:
            log.warning('%s içinde MODULE tanımı yok, atlandı', name)
            continue
        for sub in ('models',):
            if importlib.util.find_spec(f'{name}.{sub}'):
                importlib.import_module(f'{name}.{sub}')
        if module.register_pages is None and importlib.util.find_spec(f'{name}.pages'):
            pages = importlib.import_module(f'{name}.pages')
            module.register_pages = getattr(pages, 'register', None)
        if module.id not in _modules:
            register(module)


def register_all_pages() -> None:
    for m in modules():
        if m.register_pages:
            m.register_pages()
