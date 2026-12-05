"""Teklif ekranları: liste, profteklif düzeninde teklif hazırlayıcı, teklif ayarları."""
from __future__ import annotations

from datetime import date

from fastapi import Request
from fastapi.responses import Response
from nicegui import app, events, ui

from app.core import auth, files, registry, settings
from app.core.formatting import para, sayi, tarih
from app.core.permissions import CurrentUser
from app.core.ui.grid import Col, DataGrid
from app.core.ui.layout import page_header, secure_page
from app.core.ui.widgets import confirm, history_panel, run_safely

from . import pdf, sablon, service
from .models import DURUMLAR, KDV_MODLARI, Teklif, TeklifKalem

DURUM_RENK = {'taslak': 'grey', 'gonderildi': 'info', 'kabul': 'positive', 'red': 'negative',
              'suresi_doldu': 'warning', 'revize': 'grey-6'}
EDITOR_TOOLBAR = [['bold', 'italic', 'underline', 'strike'], ['removeFormat'], ['undo', 'redo']]


def _konu(t: Teklif, kalemler: dict[int, list[str]]) -> str:
    return t.konu or ', '.join(kalemler.get(t.id, []))


def _rows() -> list[dict]:
    totals = service.totals_by_id()
    from sqlmodel import select

    from app.core.db import session
    titles: dict[int, list[str]] = {}
    with session() as s:
        for k in s.exec(select(TeklifKalem).order_by(TeklifKalem.sira)):
            if k.baslik:
                titles.setdefault(k.teklif_id, []).append(k.baslik)
    rows = []
    for t in service.list_all():
        net, _vat, gross = totals.get(t.id, (0, 0, 0))
        rows.append({'id': t.id, 'no': t.gorunen_no, 'tarih': tarih(t.tarih), 'ay': t.tarih.strftime('%Y-%m'),
                     'musteri': t.musteri or '—', 'konu': _konu(t, titles), 'net': net, 'genel': gross,
                     'durum': DURUMLAR.get(t.durum, t.durum), 'durum_kod': t.durum, 'hazirlayan': t.hazirlayan})
    return rows


def cari_offers_tab(user: CurrentUser, cari_id: int) -> None:
    """Cari kartına eklenen 'Teklifler' sekmesi."""
    totals = service.totals_by_id()
    offers = service.list_all(cari_id)
    if user.can('teklif.ekle'):
        def new() -> None:
            t = service.create(user, cari_id)
            ui.navigate.to(f'/teklif/{t.id}')
        ui.button('Bu müşteriye yeni teklif', icon='add', on_click=new).props('unelevated').classes('mb-2')
    if not offers:
        ui.label('Bu cariye ait teklif yok.').classes('text-grey')
        return
    rows = [{'id': t.id, 'no': t.gorunen_no, 'tarih': tarih(t.tarih), 'konu': t.konu,
             'genel': para(totals.get(t.id, (0, 0, 0))[2]), 'durum': DURUMLAR.get(t.durum)} for t in offers]
    table = ui.table(columns=[
        {'name': 'no', 'label': 'No', 'field': 'no', 'align': 'left'},
        {'name': 'tarih', 'label': 'Tarih', 'field': 'tarih', 'align': 'left'},
        {'name': 'konu', 'label': 'Konu', 'field': 'konu', 'align': 'left'},
        {'name': 'genel', 'label': 'Toplam (KDV dahil)', 'field': 'genel', 'align': 'right'},
        {'name': 'durum', 'label': 'Durum', 'field': 'durum', 'align': 'left'},
    ], rows=rows, row_key='id').props('flat bordered dense').classes('w-full max-w-[1000px] cursor-pointer')
    table.on('row-click', lambda e: ui.navigate.to(f'/teklif/{e.args[1]["id"]}'))


# ====================================================================== düzenleyici
class Editor:
    """Teklif hazırlayıcı ekranı. Değişiklikler tamponlanır ve kısa aralıklarla otomatik kaydedilir."""

    def __init__(self, user: CurrentUser, teklif: Teklif) -> None:
        self.user = user
        self.t = teklif
        self.readonly = teklif.kilitli or not user.can('teklif.duzenle')
        self.pending_offer: dict = {}
        self.pending_items: dict[int, dict] = {}
        self.preview_version = 0
        self.templates = service.templates()
        self.template_names = [t.baslik for t in self.templates]

    # -------------------------------------------------------------- kayıt
    def mark(self, field: str, value) -> None:  # noqa: ANN001
        if not self.readonly:
            self.pending_offer[field] = value

    def mark_item(self, kalem_id: int, field: str, value) -> None:  # noqa: ANN001
        if not self.readonly:
            self.pending_items.setdefault(kalem_id, {})[field] = value

    def flush(self) -> bool:
        if not (self.pending_offer or self.pending_items):
            return False
        offer, items = self.pending_offer, self.pending_items
        self.pending_offer, self.pending_items = {}, {}
        try:
            if offer:
                self.t = service.update(self.t.id, offer, self.user)
            for kid, data in items.items():
                service.update_item(kid, data, self.user)
        except ValueError as exc:
            ui.notify(str(exc), type='negative')
        self.saved_label.text = 'Kaydedildi'
        self.totals_panel.refresh()
        self.refresh_preview()
        return True

    def refresh_preview(self) -> None:
        self.preview_version += 1
        self.iframe.props(f'src="/teklif/{self.t.id}/pdf?v={self.preview_version}#toolbar=0&view=FitH"')

    def rebuild(self) -> None:
        self.flush()
        self.items_view.refresh()
        self.totals_panel.refresh()
        self.refresh_preview()

    # -------------------------------------------------------------- ekran
    def render(self) -> None:
        t = self.t
        header = page_header(f'Teklif {t.gorunen_no}', f'{t.musteri or "Müşteri seçilmedi"} · {tarih(t.tarih)}')
        with header:
            with ui.row().classes('items-center gap-1'):
                ui.badge(DURUMLAR.get(t.durum, t.durum), color=DURUM_RENK.get(t.durum, 'grey')).classes('text-sm')
                self.saved_label = ui.label('').classes('text-xs text-grey mx-2')
                ui.button('PDF indir', icon='download', on_click=self.download).props('unelevated')
                with ui.button(icon='more_vert').props('flat round'):
                    with ui.menu():
                        if not self.readonly:
                            with ui.menu_item('Durumu değiştir…', auto_close=False):
                                with ui.menu().props('anchor="top end" self="top start"'):
                                    for key, label in DURUMLAR.items():
                                        if key != 'revize':
                                            ui.menu_item(label, on_click=lambda k=key: self.set_status(k))
                        if user_can(self.user, 'teklif.ekle'):
                            if not t.kilitli:
                                ui.menu_item('Revizyon oluştur', on_click=self.revise)
                            ui.menu_item('Kopyala (yeni teklif no)', on_click=self.copy)
                        # Diğer modüllerin katkıları (ör. İşler: "İşe dönüştür")
                        for _m, _label, fn in registry.extensions('teklif.menu', self.user):
                            fn(self.user, t)
                        if t.durum == 'taslak' and user_can(self.user, 'teklif.sil'):
                            ui.separator()
                            ui.menu_item('Teklifi sil', on_click=self.delete).classes('text-negative')
                ui.button(icon='close', on_click=lambda: ui.navigate.to('/teklif')).props('flat round') \
                    .tooltip('Listeye dön')

        if t.kilitli:
            latest = service.revisions(t)[-1]
            with ui.row().classes('items-center gap-2 p-2 rounded bg-orange-1 text-orange-10 w-full'):
                ui.icon('lock')
                ui.label('Bu teklifin yeni bir revizyonu var; bu sürüm salt okunur.')
                ui.link(f'Güncel revizyon: {latest.gorunen_no}', f'/teklif/{latest.id}')

        with ui.row().classes('w-full gap-4 no-wrap items-start'):
            with ui.column().classes('w-[560px] min-w-[420px] shrink-0 gap-3 overflow-y-auto pr-1') \
                    .style('height: calc(100vh - 150px)'):
                self._offer_card()
                self.totals_panel()
                self._quick_templates()
                ui.label('İŞ KALEMLERİ').classes('vt-card-title mt-2')
                ui.label('Her kalem PDF\'te ayrı sayfadır. Maddeli alanlarda Enter yeni madde açar; '
                         'metni seçip kalın / italik / altı çizili yapabilirsiniz.').classes('text-xs text-grey -mt-2')
                self.items_view()
                if not self.readonly:
                    ui.button('+ Yeni Kalem Ekle', on_click=self.add_item).props('outline').classes('w-full')
                with ui.expansion('Kayıt geçmişi', icon='history').classes('w-full'):
                    history_panel('teklif', t.id)
            with ui.column().classes('flex-1 min-w-[360px]').style('height: calc(100vh - 150px)'):
                with ui.row().classes('w-full items-center'):
                    ui.label('ÖNİZLEME').classes('vt-card-title')
                    ui.space()
                    ui.button('Yenile', icon='refresh', on_click=self.refresh_preview).props('flat dense')
                self.iframe = ui.element('iframe').classes('w-full flex-1 rounded border') \
                    .style('min-height: 70vh; background: #e9e9e9')
                self.refresh_preview()

        if not self.readonly:
            ui.timer(1.2, self.flush)

    def _offer_card(self) -> None:
        from app.modules.cari import service as cari_service
        t = self.t
        ro = self.readonly
        with ui.card().classes('w-full gap-2'):
            ui.label('TEKLİF BİLGİLERİ').classes('vt-card-title')
            with ui.row().classes('w-full gap-2 no-wrap'):
                ui.input('Teklif no', value=t.gorunen_no).props('outlined dense readonly').classes('w-32')
                d = ui.input('Tarih', value=t.tarih.isoformat()).props('outlined dense type=date').classes('flex-1')
                d.on_value_change(lambda e: self.mark('tarih', _date(e.value)))
                g = ui.number('Geçerlilik (gün)', value=t.gecerlilik_gun, min=0, precision=0) \
                    .props('outlined dense').classes('w-36')
                g.on_value_change(lambda e: self.mark('gecerlilik_gun', int(e.value or 0)))
            with ui.row().classes('w-full gap-1 no-wrap items-center'):
                cari_sel = ui.select(cari_service.options('musteri'), label='Cari kartı (müşteri)', value=t.cari_id,
                                     with_input=True, clearable=True).props('outlined dense').classes('flex-1')
                plus = ui.button(icon='person_add').props('flat round dense').tooltip('Yeni müşteri')
            musteri = ui.input('Müşteri (PDF\'te görünen)', value=t.musteri).props('outlined dense').classes('w-full')
            adres = ui.input('Adres', value=t.adres, placeholder='İl / adres').props('outlined dense') \
                .classes('w-full')
            konu = ui.input('Konu (liste ve aramada görünür)', value=t.konu,
                            placeholder='Ör. Belediye barınağı için 20 adet köpek kafesi') \
                .props('outlined dense').classes('w-full')
            ozet = ui.switch('PDF sonuna özet ve genel toplam sayfası ekle', value=t.ozet_sayfasi)
            ic = ui.textarea('İç not (PDF\'e basılmaz)', value=t.ic_not).props('outlined dense autogrow') \
                .classes('w-full')
            musteri.on_value_change(lambda e: self.mark('musteri', e.value or ''))
            adres.on_value_change(lambda e: self.mark('adres', e.value or ''))
            konu.on_value_change(lambda e: self.mark('konu', e.value or ''))
            ozet.on_value_change(lambda e: self.mark('ozet_sayfasi', bool(e.value)))
            ic.on_value_change(lambda e: self.mark('ic_not', e.value or ''))

            def cari_changed(e: events.ValueChangeEventArguments) -> None:
                self.mark('cari_id', e.value)
                if e.value:
                    c = cari_service.get(e.value)
                    if c:
                        musteri.value = c.unvan
                        adres.value = c.tam_adres

            cari_sel.on_value_change(cari_changed)

            def new_customer() -> None:
                from app.modules.cari.pages import quick_create_dialog

                def created(c) -> None:  # noqa: ANN001
                    cari_sel.set_options(cari_service.options('musteri'), value=c.id)
                quick_create_dialog(self.user, created, musteri.value or '')

            plus.on_click(new_customer)
            if ro:
                for el in (d, g, cari_sel, musteri, adres, konu, ozet, ic):
                    el.disable()
                plus.set_visibility(False)
            elif not self.user.can('cari.ekle'):
                plus.set_visibility(False)

    @ui.refreshable_method
    def totals_panel(self) -> None:
        tot = service.totals(self.t.id)
        with ui.card().classes('w-full gap-1'):
            ui.label('TUTAR VE KÂRLILIK (yalnız içeride görünür)').classes('vt-card-title')
            with ui.grid(columns=3).classes('w-full gap-x-4 gap-y-0'):
                for label, value in (('KDV hariç', para(tot.net)), ('KDV', para(tot.kdv)),
                                     ('Genel toplam', para(tot.genel)), ('Tahmini maliyet', para(tot.maliyet)),
                                     ('Kâr', para(tot.kar)),
                                     ('Marj', '—' if tot.marj is None else f'%{sayi(tot.marj, 1)}')):
                    with ui.column().classes('gap-0'):
                        ui.label(label).classes('text-xs text-grey')
                        cls = 'font-bold'
                        if label in ('Kâr', 'Marj') and tot.net:
                            cls += ' text-positive' if tot.kar >= 0 else ' text-negative'
                        ui.label(value).classes(cls)

    def _quick_templates(self) -> None:
        if self.readonly or not self.template_names:
            return
        with ui.card().classes('w-full gap-1'):
            ui.label('ŞABLONDAN KALEM EKLE').classes('vt-card-title')
            with ui.row().classes('gap-1'):
                for name in self.template_names:
                    ui.chip(name, on_click=lambda n=name: self.add_item(n)).props('outline clickable dense')

    @ui.refreshable_method
    def items_view(self) -> None:
        kalemler = service.items(self.t.id)
        if not kalemler:
            ui.label('Henüz kalem yok.').classes('text-grey')
        for i, k in enumerate(kalemler, start=1):
            self._item_card(i, k, len(kalemler))

    def _item_card(self, index: int, k: TeklifKalem, count: int) -> None:
        ro = self.readonly
        m = lambda f: (lambda e: self.mark_item(k.id, f, e.value))  # noqa: E731
        with ui.card().classes('w-full gap-2'):
            with ui.row().classes('w-full items-center gap-1 no-wrap'):
                ui.badge(str(index), color='secondary').classes('text-black text-sm')
                title = ui.input('İş başlığı', value=k.baslik, placeholder='Ör. KÖPEK KAFESİ') \
                    .props('outlined dense').classes('flex-1')
                title.on_value_change(m('baslik'))
                if not ro:
                    ui.button(icon='arrow_upward', on_click=lambda: self.move(k.id, -1)) \
                        .props('flat round dense').set_enabled(index > 1)
                    ui.button(icon='delete', on_click=lambda: confirm(
                        'Kalemi sil', f'{index}. kalem silinsin mi?', lambda: self.delete_item(k.id))) \
                        .props('flat round dense color=negative')
            with ui.row().classes('w-full items-end gap-2 no-wrap'):
                tpl = ui.select(['— Yok —'] + self.template_names, label='Şablon',
                                value=k.sablon if k.sablon in self.template_names else '— Yok —') \
                    .props('outlined dense').classes('flex-1')
                olcu = ui.input('Ölçü (en x boy, metre)', value=k.olcu, placeholder='5x4') \
                    .props('outlined dense').classes('w-40')
                olcu.on_value_change(m('olcu'))
                tpl.on_value_change(lambda e: self.mark_item(k.id, 'sablon', '' if e.value == '— Yok —' else e.value))
            if not ro:
                ui.button('↻ Malzemeyi şablondan yeniden hesapla',
                          on_click=lambda: self.apply_template(k.id, tpl.value)).props('flat dense no-caps') \
                    .classes('-mt-1')
            fields = []
            for label, field in (('KAPSAM VE ÖLÇÜLER', 'kapsam'), ('MALZEME', 'malzeme')):
                ui.label(label).classes('text-xs font-semibold opacity-70 mt-1')
                ed = _editor(getattr(k, field) or '', '3.5rem')
                ed.on_value_change(m(field))
                fields.append(ed)
            teslim = ui.input('Teslimat', value=k.teslimat).props('outlined dense').classes('w-full')
            teslim.on_value_change(m('teslimat'))
            with ui.row().classes('w-full gap-2 no-wrap items-end'):
                etiket = ui.input('Fiyat etiketi', value=k.fiyat_etiketi).props('outlined dense').classes('flex-1')
                tutar = ui.number('Tutar (₺)', value=k.tutar or None, min=0, precision=2) \
                    .props('outlined dense').classes('w-40')
            with ui.row().classes('w-full gap-2 no-wrap items-center'):
                kdv = ui.toggle(KDV_MODLARI, value=k.kdv_mod).props('dense no-caps')
                oran = ui.select({20: '%20', 10: '%10', 1: '%1', 0: '%0'}, value=k.kdv_orani, label='KDV oranı') \
                    .props('outlined dense').classes('w-28')
            etiket.on_value_change(m('fiyat_etiketi'))
            tutar.on_value_change(lambda e: self.mark_item(k.id, 'tutar', float(e.value or 0)))
            kdv.on_value_change(m('kdv_mod'))
            oran.on_value_change(m('kdv_orani'))
            ui.label('NOTLAR').classes('text-xs font-semibold opacity-70 mt-1')
            notes = _editor(k.notlar or '', '2.5rem')
            notes.on_value_change(m('notlar'))
            self._image_row(k)
            self._cost_box(k)
            if ro:
                for el in [title, tpl, olcu, teslim, etiket, tutar, kdv, oran, notes, *fields]:
                    el.disable()

    def _image_row(self, k: TeklifKalem) -> None:
        with ui.row().classes('w-full items-center gap-2'):
            ui.label('ÖRNEK GÖRSEL').classes('text-xs font-semibold opacity-70')
            if k.gorsel:
                ui.image(f'/teklif/gorsel/{k.id}?v={self.preview_version}').classes('w-24 h-16 rounded') \
                    .props('fit=cover')
                if not self.readonly:
                    ui.button('Kaldır', on_click=lambda: self.set_image(k.id, '')).props('flat dense color=negative')
            else:
                ui.label('Görsel yok').classes('text-xs text-grey')
            if not self.readonly:
                async def upload(e: events.UploadEventArguments) -> None:
                    rel, _ = files.save_bytes(await e.file.read(), e.file.name, 'teklif')
                    self.set_image(k.id, rel)
                ui.upload(label='🖼 Görsel ekle', auto_upload=True, on_upload=upload, max_file_size=10_000_000) \
                    .props('accept="image/*" flat dense').classes('w-48')

    def _cost_box(self, k: TeklifKalem) -> None:
        cost = service.item_cost(k)
        net = k.tutarlar()[0]
        margin = f' · Marj %{sayi((net - cost) / net * 100, 1)}' if net and cost else ''
        with ui.expansion(f'Maliyet: {para(cost)}{margin}', icon='calculate').classes('w-full') \
                .props('dense header-class="text-sm"'):
            ui.label('Stok kartlarına bağlanan miktarlardan (şablondaki "stok:" satırları) ortalama maliyetle '
                     'hesaplanır. Reçetesi olan mamuller reçete maliyetiyle hesaplanır.').classes('text-xs text-grey')
            lines = k.stok_listesi()
            try:
                from app.modules.stok import service as stok
                options = {m.kod: f'{m.kod} · {m.ad} ({m.birim})' for m in stok.list_materials(False)}
            except ImportError:
                options = {}
            rows_box = ui.column().classes('w-full gap-1')

            def save_lines() -> None:
                self.mark_item(k.id, 'stok_kalemleri', [[c, q] for c, q in lines if c])

            def draw() -> None:
                rows_box.clear()
                with rows_box:
                    for idx, line in enumerate(lines):
                        with ui.row().classes('w-full items-center gap-1 no-wrap'):
                            sel = ui.select({**options, **({line[0]: line[0]} if line[0] not in options else {})},
                                            value=line[0], with_input=True).props('outlined dense').classes('flex-1')
                            qty = ui.number(value=line[1], min=0).props('outlined dense').classes('w-24')
                            sel.on_value_change(lambda e, i=idx: (lines[i].__setitem__(0, e.value), save_lines()))
                            qty.on_value_change(lambda e, i=idx: (lines[i].__setitem__(1, float(e.value or 0)),
                                                                  save_lines()))
                            if not self.readonly:
                                ui.button(icon='close', on_click=lambda i=idx: (lines.pop(i), save_lines(), draw())) \
                                    .props('flat round dense')
                            else:
                                sel.disable()
                                qty.disable()

            draw()
            if not self.readonly:
                with ui.row().classes('w-full items-center gap-2'):
                    ui.button('Stok kalemi ekle', icon='add', on_click=lambda: (lines.append(['', 1]), draw())) \
                        .props('flat dense')
                    ui.space()
                    manual = ui.number('Elle maliyet (₺)', value=k.maliyet_elle, min=0) \
                        .props('outlined dense clearable').classes('w-44').tooltip('Doluysa stoktan hesaplanan maliyet yerine kullanılır')
                    manual.on_value_change(lambda e: self.mark_item(k.id, 'maliyet_elle', e.value))

    # -------------------------------------------------------------- işlemler
    def add_item(self, template: str | None = None) -> None:
        self.flush()
        if run_safely(service.add_item, self.t.id, self.user, template) is not None:
            self.rebuild()
            if template:
                ui.notify(f'{template} eklendi — ölçüyü girin, "yeniden hesapla" ile malzeme hesaplansın')

    def apply_template(self, kalem_id: int, name: str | None) -> None:
        if not name or name == '— Yok —':
            ui.notify('Önce bir şablon seçin.', type='warning')
            return
        self.flush()
        if run_safely(service.apply_template, kalem_id, name, self.user, success='Şablon uygulandı.'):
            self.rebuild()

    def delete_item(self, kalem_id: int) -> None:
        self.flush()
        run_safely(service.delete_item, kalem_id, self.user)
        self.rebuild()

    def move(self, kalem_id: int, direction: int) -> None:
        self.flush()
        run_safely(service.move_item, kalem_id, direction)
        self.rebuild()

    def set_image(self, kalem_id: int, rel: str) -> None:
        self.flush()
        run_safely(service.update_item, kalem_id, {'gorsel': rel}, self.user)
        self.rebuild()

    def set_status(self, durum: str) -> None:
        self.flush()
        run_safely(service.set_status, self.t.id, durum, self.user, success='Durum güncellendi.')
        ui.navigate.reload()

    def revise(self) -> None:
        self.flush()
        new = run_safely(service.create_revision, self.t.id, self.user)
        if new:
            ui.navigate.to(f'/teklif/{new.id}')

    def copy(self) -> None:
        self.flush()
        new = run_safely(service.copy, self.t.id, self.user)
        if new:
            ui.navigate.to(f'/teklif/{new.id}')

    def delete(self) -> None:
        def go() -> None:
            if run_safely(service.delete, self.t.id, self.user) is None:
                ui.navigate.to('/teklif')
        confirm('Teklifi sil', f'{self.t.gorunen_no} numaralı taslak teklif silinsin mi?', go)

    def download(self) -> None:
        self.flush()
        t = service.get(self.t.id)
        ui.download.content(pdf.build(t, service.items(t.id)), pdf.filename(t), 'application/pdf')


def _editor(value: str, min_height: str) -> ui.editor:
    ed = ui.editor(value=value).props(f'dense min-height={min_height}').classes('w-full')
    ed._props['toolbar'] = EDITOR_TOOLBAR
    return ed


def user_can(user: CurrentUser, perm: str) -> bool:
    return user.can(perm)


def _date(text: str | None) -> date:
    try:
        return date.fromisoformat(text) if text else date.today()
    except ValueError:
        return date.today()


# ====================================================================== kayıt
def register() -> None:
    @app.get('/teklif/{teklif_id}/pdf')
    def teklif_pdf(teklif_id: int, request: Request) -> Response:  # noqa: ARG001
        user = auth.current_user()
        if user is None or not user.can('teklif.goruntule'):
            return Response('Yetkisiz', status_code=403)
        t = service.get(teklif_id)
        if t is None:
            return Response('Bulunamadı', status_code=404)
        data = pdf.build(t, service.items(t.id))
        return Response(data, media_type='application/pdf',
                        headers={'Content-Disposition': f'inline; filename="teklif_{t.gorunen_no}.pdf"',
                                 'Cache-Control': 'no-store'})

    @app.get('/teklif/gorsel/{kalem_id}')
    def teklif_gorsel(kalem_id: int) -> Response:
        from fastapi.responses import FileResponse

        from app.core.db import session
        user = auth.current_user()
        if user is None or not user.can('teklif.goruntule'):
            return Response(status_code=403)
        with session() as s:
            k = s.get(TeklifKalem, kalem_id)
        if k is None or not k.gorsel:
            return Response(status_code=404)
        try:
            path = files.absolute(k.gorsel)
        except ValueError:
            return Response(status_code=404)
        return FileResponse(path) if path.exists() else Response(status_code=404)

    @secure_page('/teklif', 'Teklifler', permission='teklif.goruntule', module_id='teklif')
    def liste(user: CurrentUser) -> None:
        header = page_header('Teklifler', 'Fiyat teklifleri, revizyonlar ve durumları')
        if user.can('teklif.ekle'):
            def new() -> None:
                t = service.create(user)
                ui.navigate.to(f'/teklif/{t.id}')
            with header:
                ui.button('Yeni teklif', icon='add', on_click=new).props('unelevated')
        DataGrid([
            Col('no', 'Teklif no', width=110), Col('tarih', 'Tarih', width=110), Col('musteri', 'Müşteri', flex=2),
            Col('konu', 'Konu / iş kalemleri', flex=3), Col('net', 'KDV hariç', 'money', width=140, total=True),
            Col('genel', 'Genel toplam', 'money', width=150, total=True), Col('durum', 'Durum', width=130),
            Col('hazirlayan', 'Hazırlayan', width=140), Col('ay', 'Ay', hide=True),
        ], _rows, on_open=lambda r: ui.navigate.to(f'/teklif/{r["id"]}'),
            groupable={'durum': 'Durum', 'musteri': 'Müşteri', 'ay': 'Ay', 'hazirlayan': 'Hazırlayan'},
            filename='teklifler',
            row_class='p => p.data && p.data.durum_kod === "revize" ? "vt-row-muted" : ""')

    @secure_page('/teklif/ayarlar', 'Teklif ayarları', permission='teklif.ayarlar', module_id='teklif')
    def ayarlar(user: CurrentUser) -> None:
        page_header('Teklif ayarları', 'Numaralama, varsayılanlar ve iş şablonları')
        with ui.row().classes('w-full gap-6 items-start'):
            with ui.card().classes('w-[380px] gap-2'):
                ui.label('GENEL').classes('vt-card-title')
                start = ui.number('Teklif numarası başlangıcı', value=settings.get('teklif.baslangic_no'), min=1,
                                  precision=0).props('outlined dense')
                ui.label(f'Sıradaki teklif no: {service.next_no()}').classes('text-xs text-grey -mt-1')
                title = ui.input('Sayfa başlığı', value=settings.get('teklif.sayfa_basligi')).props('outlined dense')
                deliver = ui.input('Varsayılan teslimat', value=settings.get('teklif.varsayilan_teslimat')) \
                    .props('outlined dense')
                valid = ui.number('Geçerlilik (gün)', value=settings.get('teklif.gecerlilik_gun'), min=0,
                                  precision=0).props('outlined dense')
                vat = ui.select({20: '%20', 10: '%10', 1: '%1', 0: '%0'}, value=settings.get('teklif.kdv_orani'),
                                label='Varsayılan KDV oranı').props('outlined dense')
                summary = ui.switch('Yeni tekliflerde özet sayfası', value=settings.get('teklif.ozet_sayfasi'))

                def save_general() -> None:
                    settings.set('teklif.baslangic_no', int(start.value or 1), user)
                    settings.set('teklif.sayfa_basligi', (title.value or '').strip() or 'DETAYLI FİYAT TEKLİFİ', user)
                    settings.set('teklif.varsayilan_teslimat', (deliver.value or '').strip(), user)
                    settings.set('teklif.gecerlilik_gun', int(valid.value or 0), user)
                    settings.set('teklif.kdv_orani', int(vat.value or 0), user)
                    settings.set('teklif.ozet_sayfasi', bool(summary.value), user)
                    ui.notify('Kaydedildi.', type='positive')

                ui.button('Kaydet', icon='save', on_click=save_general).props('unelevated')
            with ui.card().classes('flex-1 min-w-[480px] gap-2'):
                ui.label('İŞ ŞABLONLARI').classes('vt-card-title')
                ui.markdown(
                    'Her iş `# Başlık` ile başlar. `anahtar:` arama kelimeleri, `kapsam:` Kapsam ve Ölçüler maddesi, '
                    '`-` ile başlayan satırlar malzemedir, `fiyat:` fiyat etiketi, `not:` not maddesi, '
                    '`teslimat:` teslimat metni, `stok: KOD miktar` maliyet için stok kartı (PDF\'e basılmaz).  \n'
                    'Süslü parantez içi hesaplanır: `{en}`, `{boy}` (metre), `{encm}`, `{boycm}`, `{alan}` (m²), '
                    '`{cevre}` (m); ör. `{en*2}`, `{yukari(boy)+1}`. profteklif\'teki şablonlar aynen yapıştırılabilir.'
                ).classes('text-sm')
                text = ui.textarea(value=settings.get('teklif.sablonlar')).props('outlined autogrow') \
                    .classes('w-full font-mono text-sm').style('font-family: Consolas, monospace')
                info = ui.label().classes('text-xs text-grey')

                def check() -> None:
                    parsed = sablon.parse(text.value or '')
                    info.text = f'{len(parsed)} şablon: ' + ', '.join(p.baslik for p in parsed)

                text.on_value_change(check)
                check()

                def save_templates() -> None:
                    if not sablon.parse(text.value or ''):
                        ui.notify('Hiç şablon bulunamadı; her iş "# Başlık" satırıyla başlamalı.', type='negative')
                        return
                    settings.set('teklif.sablonlar', text.value, user)
                    ui.notify('Şablonlar kaydedildi.', type='positive')

                def reset() -> None:
                    text.value = sablon.DEFAULT_TEMPLATES
                    ui.notify('Varsayılan şablonlar yüklendi; kaydetmeyi unutmayın.')

                with ui.row().classes('gap-2'):
                    ui.button('Şablonları kaydet', icon='save', on_click=save_templates).props('unelevated')
                    ui.button('Varsayılana döndür', on_click=lambda: confirm(
                        'Varsayılan şablonlar', 'Kutudaki şablonlar varsayılanlarla değiştirilsin mi?', reset)) \
                        .props('flat')

    @secure_page('/teklif/{teklif_id}', 'Teklif', permission='teklif.goruntule', module_id='teklif')
    def duzenle(user: CurrentUser, teklif_id: int) -> None:
        t = service.get(teklif_id)
        if t is None:
            ui.label('Teklif bulunamadı.')
            return
        Editor(user, t).render()
