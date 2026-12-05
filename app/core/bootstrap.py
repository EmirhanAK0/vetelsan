"""Uygulamanın arayüzden bağımsız hazırlığı: modülleri yükle, şemayı güncelle, varsayılanları ekle."""
from __future__ import annotations

from . import registry, seed

_loaded = False
_done = False


def load_definitions() -> None:
    """Çekirdek ve iş modüllerini (ve tablolarını) yükler."""
    global _loaded
    if _loaded:
        return
    from .pages import CORE_MODULES
    for m in CORE_MODULES:
        if registry.get(m.id) is None:
            registry.register(m)
    registry.discover()
    _loaded = True


def bootstrap() -> None:
    global _done
    if _done:
        return
    load_definitions()
    from . import migrate
    migrate.upgrade()
    seed.seed()
    for m in registry.modules():
        if m.seed:
            m.seed()
    _done = True
