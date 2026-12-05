from app.core.registry import MenuItem, Module, Notice, SearchResult


def _search(text: str, user) -> list[SearchResult]:  # noqa: ANN001
    from . import service
    return [SearchResult(f'{m.kod} · {m.ad}', 'Malzeme' + (f' · RAL {m.ral}' if m.ral else ''),
                         f'/stok/malzeme/{m.id}', 'inventory_2') for m in service.search(text)]


def _notifications(user) -> list[Notice]:  # noqa: ANN001
    from . import service
    crit = service.critical()
    if not crit:
        return []
    names = ', '.join(m.ad for m, _ in crit[:3]) + (' …' if len(crit) > 3 else '')
    return [Notice(f'{len(crit)} malzeme kritik stokta: {names}', '/stok', 'warning')]


def _card(user) -> None:  # noqa: ANN001
    from nicegui import ui

    from app.core.formatting import para
    from app.core.pages.dashboard import kpi

    from . import service
    lv = service.levels()
    value = sum(max(sum(lv.get(m.id, {}).values()), 0) * m.maliyet for m in service.list_materials())
    kpi('Stok değeri', para(value), 'inventory_2', on_click=lambda: ui.navigate.to('/stok'))
    crit = service.critical()
    kpi('Kritik stok', str(len(crit)), 'warning', 'minimum seviyenin altında',
        on_click=lambda: ui.navigate.to('/stok'))


def _seed() -> None:
    from . import service
    service.seed()


MODULE = Module(
    id='stok', name='Stok', icon='inventory_2', group='Operasyon', order=10,
    description='Hammadde, toz boya, sarf, aksesuar ve mamul stoğu.',
    menu=[
        MenuItem('Malzemeler', '/stok', 'inventory_2'),
        MenuItem('Stok hareketleri', '/stok/hareketler', 'swap_vert'),
        MenuItem('Stok sayımı', '/stok/sayim', 'fact_check', 'stok.duzenle'),
        MenuItem('Kategori ve depolar', '/stok/tanimlar', 'category', 'stok.duzenle'),
    ],
    search=_search,
    notifications=_notifications,
    dashboard_cards=[_card],
    seed=_seed,
)
