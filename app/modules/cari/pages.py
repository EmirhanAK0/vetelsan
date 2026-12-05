"""Cari hesap ekranları."""
from __future__ import annotations

from collections.abc import Callable

from nicegui import ui

from app.core import registry
from app.core.formatting import tarih
from app.core.permissions import CurrentUser
from app.core.ui.grid import Col, DataGrid
from app.core.ui.layout import page_header, secure_page
from app.core.ui.widgets import attachments_panel, history_panel, run_safely

from . import service
from .models import CARI_TURLERI, Cari


def cari_form(cari: Cari | None) -> dict:
    """Form alanlarını çizer; {alan: eleman} döndürür."""
    c = cari or Cari(kod='', unvan='')
    f: dict = {}
    with ui.grid(columns='repeat(auto-fill, minmax(260px, 1fr))').classes('w-full gap-3'):
        f['unvan'] = ui.input('Unvan *', value=c.unvan).props('outlined dense').classes('col-span-2')
        f['tur'] = ui.select(CARI_TURLERI, label='Tür', value=c.tur).props('outlined dense')
        f['yetkili'] = ui.input('Yetkili kişi', value=c.yetkili).props('outlined dense')
        f['telefon'] = ui.input('Telefon', value=c.telefon).props('outlined dense')
        f['eposta'] = ui.input('E-posta', value=c.eposta).props('outlined dense')
        f['il'] = ui.input('İl', value=c.il).props('outlined dense')
        f['ilce'] = ui.input('İlçe', value=c.ilce).props('outlined dense')
        f['adres'] = ui.input('Adres', value=c.adres).props('outlined dense').classes('col-span-2')
        f['vergi_dairesi'] = ui.input('Vergi dairesi', value=c.vergi_dairesi).props('outlined dense')
        f['vergi_no'] = ui.input('Vergi / TC no', value=c.vergi_no).props('outlined dense')
        f['etiketler'] = ui.input('Etiketler (virgülle)', value=c.etiketler).props('outlined dense')
        f['aktif'] = ui.switch('Aktif', value=c.aktif)
    f['notlar'] = ui.textarea('Notlar', value=c.notlar).props('outlined dense autogrow').classes('w-full')
    return f


def form_values(f: dict) -> dict:
    return {k: el.value for k, el in f.items()}


def quick_create_dialog(user: CurrentUser, on_created: Callable[[Cari], None], unvan: str = '') -> None:
    """Başka ekranlardan (ör. teklif) hızlıca yeni müşteri açmak için."""
    with ui.dialog() as dlg, ui.card().classes('w-[460px] gap-2'):
        ui.label('Yeni müşteri').classes('text-lg font-bold')
        name = ui.input('Unvan / Ad soyad *', value=unvan).props('outlined dense autofocus').classes('w-full')
        phone = ui.input('Telefon').props('outlined dense').classes('w-full')
        city = ui.input('İl').props('outlined dense').classes('w-full')
        address = ui.input('Adres').props('outlined dense').classes('w-full')

        def save() -> None:
            cari = run_safely(service.save, {'unvan': name.value, 'telefon': phone.value, 'il': city.value,
                                             'adres': address.value, 'tur': 'musteri'}, user)
            if cari:
                dlg.close()
                on_created(cari)

        with ui.row().classes('w-full justify-end'):
            ui.button('Vazgeç', on_click=dlg.close).props('flat')
            ui.button('Kaydet', on_click=save).props('unelevated')
    dlg.open()


def _rows() -> list[dict]:
    return [{'id': c.id, 'kod': c.kod, 'unvan': c.unvan, 'tur': CARI_TURLERI.get(c.tur, c.tur),
             'yetkili': c.yetkili, 'telefon': c.telefon, 'il': c.il or '', 'vergi_no': c.vergi_no,
             'etiketler': c.etiketler, 'durum': 'Aktif' if c.aktif else 'Pasif', 'aktif': c.aktif,
             'kayit': tarih(c.created_at)} for c in service.list_all()]


def register() -> None:
    @secure_page('/cari', 'Cari Hesaplar', permission='cari.goruntule', module_id='cari')
    def liste(user: CurrentUser) -> None:
        header = page_header('Cari Hesaplar', 'Müşteriler ve tedarikçiler')
        if user.can('cari.ekle'):
            with header:
                ui.button('Yeni cari', icon='person_add', on_click=lambda: ui.navigate.to('/cari/yeni')) \
                    .props('unelevated')
        DataGrid([
            Col('kod', 'Kod', width=90), Col('unvan', 'Unvan', flex=3), Col('tur', 'Tür', width=170),
            Col('yetkili', 'Yetkili'), Col('telefon', 'Telefon'), Col('il', 'İl', width=120),
            Col('vergi_no', 'Vergi no'), Col('etiketler', 'Etiketler'), Col('durum', 'Durum', width=90),
        ], _rows, on_open=lambda r: ui.navigate.to(f'/cari/{r["id"]}'),
            groupable={'tur': 'Tür', 'il': 'İl', 'durum': 'Durum'}, filename='cariler',
            row_class='p => p.data && p.data.aktif === false ? "vt-row-muted" : ""')

    @secure_page('/cari/yeni', 'Yeni cari', permission='cari.ekle', module_id='cari')
    def yeni(user: CurrentUser) -> None:
        page_header('Yeni cari')
        with ui.card().classes('w-full max-w-[1000px]'):
            f = cari_form(None)

            def save() -> None:
                cari = run_safely(service.save, form_values(f), user, success='Cari kaydedildi.')
                if cari:
                    ui.navigate.to(f'/cari/{cari.id}')

            with ui.row().classes('w-full justify-end'):
                ui.button('Vazgeç', on_click=lambda: ui.navigate.to('/cari')).props('flat')
                ui.button('Kaydet', icon='save', on_click=save).props('unelevated')

    @secure_page('/cari/{cari_id}', 'Cari kartı', permission='cari.goruntule', module_id='cari')
    def detay(user: CurrentUser, cari_id: int) -> None:
        cari = service.get(cari_id)
        if cari is None:
            ui.label('Cari bulunamadı.')
            return
        header = page_header(cari.unvan, f'{cari.kod} · {CARI_TURLERI.get(cari.tur)}'
                             + ('' if cari.aktif else ' · PASİF'))
        with header:
            ui.button('Listeye dön', icon='arrow_back', on_click=lambda: ui.navigate.to('/cari')).props('flat')
        can_edit = user.can('cari.duzenle')
        ext = registry.extensions('cari.detay', user)
        with ui.tabs().classes('w-full').props('align=left') as tabs:
            t_genel = ui.tab('Genel')
            t_ext = [ui.tab(label) for _m, label, _fn in ext]
            t_files = ui.tab('Dosyalar')
            t_hist = ui.tab('Geçmiş')
        with ui.tab_panels(tabs, value=t_genel).classes('w-full bg-transparent'):
            with ui.tab_panel(t_genel):
                with ui.card().classes('w-full max-w-[1000px]'):
                    f = cari_form(cari)
                    if not can_edit:
                        for el in f.values():
                            el.disable()
                    else:
                        def save() -> None:
                            run_safely(service.save, form_values(f), user, cari_id, success='Kaydedildi.')
                        with ui.row().classes('w-full justify-end'):
                            ui.button('Kaydet', icon='save', on_click=save).props('unelevated')
            for tab, (_m, _label, fn) in zip(t_ext, ext):
                with ui.tab_panel(tab):
                    fn(user, cari_id)
            with ui.tab_panel(t_files):
                attachments_panel('cari', cari_id, user, can_edit)
            with ui.tab_panel(t_hist):
                history_panel('cari', cari_id)
