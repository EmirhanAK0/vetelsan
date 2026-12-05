from app.core.registry import STANDARD_ACTIONS, MenuItem, Module, Notice, SearchResult


def _search(text: str, user) -> list[SearchResult]:  # noqa: ANN001
    from . import service
    return [SearchResult(f'{j.no} · {j.ad}', f'İş · {j.musteri or "—"} · {j.durum}', f'/isler/{j.id}',
                         'precision_manufacturing') for j in service.search(text)]


def _notifications(user) -> list[Notice]:  # noqa: ANN001
    from . import service
    notes = []
    late = service.late()
    if late:
        names = ', '.join(j.ad for j in late[:3]) + (' …' if len(late) > 3 else '')
        notes.append(Notice(f'{len(late)} işin teslim tarihi geçti: {names}', '/isler', 'negative'))
    soon = service.due_soon()
    if soon:
        names = ', '.join(j.ad for j in soon[:3]) + (' …' if len(soon) > 3 else '')
        notes.append(Notice(f'{len(soon)} işin teslimi yaklaşıyor: {names}', '/isler', 'warning'))
    return notes


def _card(user) -> None:  # noqa: ANN001
    from datetime import date

    from nicegui import ui

    from app.core.formatting import para
    from app.core.pages.dashboard import kpi

    from . import service
    jobs = service.list_all()
    open_ = [j for j in jobs if service.is_open(j)]
    late = [j for j in open_ if service.is_late(j)]
    kpi('Devam eden işler', str(len(open_)), 'precision_manufacturing',
        f'{len(late)} tanesi gecikmiş' if late else 'gecikmiş iş yok', on_click=lambda: ui.navigate.to('/isler'))
    month = date.today().strftime('%Y-%m')
    done = [j for j in jobs if j.durum == service.done_status() and j.bitis and j.bitis.strftime('%Y-%m') == month]
    costs = service.costs_by_id()
    kpi('Bu ay teslim edilen', str(len(done)), 'local_shipping',
        'Kâr: ' + para(sum(costs[j.id].kar for j in done)), on_click=lambda: ui.navigate.to('/isler'))


def _cari_tab(user, cari_id: int) -> None:  # noqa: ANN001
    from .pages import cari_jobs_tab
    cari_jobs_tab(user, cari_id)


def _offer_menu(user, teklif) -> None:  # noqa: ANN001
    from .pages import offer_menu
    offer_menu(user, teklif)


MODULE = Module(
    id='isler', name='İşler / Üretim', icon='precision_manufacturing', group='Operasyon', order=20,
    description='Kafes üretimi, yakalama ekipmanı, fason boya, demir doğrama ve montaj işleri.',
    actions={**STANDARD_ACTIONS, 'ayarlar': 'Üretim akışı ve iş ayarları'},
    menu=[
        MenuItem('İşler / Üretim', '/isler', 'precision_manufacturing'),
        MenuItem('İş ayarları', '/isler/ayarlar', 'tune', 'isler.ayarlar'),
    ],
    search=_search,
    notifications=_notifications,
    dashboard_cards=[_card],
    extensions={'cari.detay': [('İşler', _cari_tab)], 'teklif.menu': [('İş', _offer_menu)]},
)
