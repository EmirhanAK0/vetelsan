from app.core.registry import STANDARD_ACTIONS, MenuItem, Module, SearchResult


def _search(text: str, user) -> list[SearchResult]:  # noqa: ANN001
    from . import service
    from .models import DURUMLAR
    return [SearchResult(f'Teklif {t.gorunen_no} · {t.musteri or "—"}',
                         f'{DURUMLAR.get(t.durum)}' + (f' · {t.konu}' if t.konu else ''), f'/teklif/{t.id}',
                         'request_quote') for t in service.search(text)]


def _card(user) -> None:  # noqa: ANN001
    from datetime import date

    from nicegui import ui

    from app.core.formatting import para
    from app.core.pages.dashboard import kpi

    from . import service
    totals = service.totals_by_id()
    offers = service.list_all()
    open_ = [t for t in offers if t.durum in ('taslak', 'gonderildi')]
    open_total = sum(totals.get(t.id, (0, 0, 0))[2] for t in open_)
    month = date.today().strftime('%Y-%m')
    won = [t for t in offers if t.durum == 'kabul' and t.tarih.strftime('%Y-%m') == month]
    kpi('Açık teklifler', str(len(open_)), 'request_quote', para(open_total) + ' (KDV dahil)',
        on_click=lambda: ui.navigate.to('/teklif'))
    kpi('Bu ay kabul edilen', str(len(won)), 'task_alt',
        para(sum(totals.get(t.id, (0, 0, 0))[2] for t in won)), on_click=lambda: ui.navigate.to('/teklif'))


def _cari_tab(user, cari_id: int) -> None:  # noqa: ANN001
    from .pages import cari_offers_tab
    cari_offers_tab(user, cari_id)


MODULE = Module(
    id='teklif', name='Teklifler', icon='request_quote', group='Satış', order=20,
    description='profteklif yapısında fiyat teklifi hazırlayıcı ve teklif arşivi.',
    actions={**STANDARD_ACTIONS, 'ayarlar': 'Teklif ayarları ve şablonlar'},
    menu=[
        MenuItem('Teklifler', '/teklif', 'request_quote'),
        MenuItem('Teklif ayarları', '/teklif/ayarlar', 'tune', 'teklif.ayarlar'),
    ],
    search=_search,
    dashboard_cards=[_card],
    extensions={'cari.detay': [('Teklifler', _cari_tab)]},
)
