from app.core.registry import MenuItem, Module, SearchResult


def _search(text: str, user) -> list[SearchResult]:  # noqa: ANN001
    from . import service
    return [SearchResult(c.unvan, f'Cari · {c.kod}' + (f' · {c.il}' if c.il else ''), f'/cari/{c.id}', 'contacts')
            for c in service.search(text)]


MODULE = Module(
    id='cari', name='Cari Hesaplar', icon='contacts', group='Satış', order=10,
    description='Müşteri ve tedarikçi kartları; teklif, iş ve faturaların ortak temeli.',
    menu=[MenuItem('Cari Hesaplar', '/cari', 'contacts')],
    search=_search,
)
