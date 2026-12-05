"""Stok ekranları."""
from __future__ import annotations

from collections.abc import Callable
from datetime import date

from nicegui import ui
from sqlmodel import select

from app.core.db import session
from app.core.formatting import para, sayi, tarih
from app.core.models import Definition
from app.core.permissions import CurrentUser
from app.core.ui.grid import Col, DataGrid
from app.core.ui.layout import page_header, secure_page
from app.core.ui.widgets import attachments_panel, confirm, history_panel, run_safely

from . import service
from .models import HAREKET_TURLERI, KATEGORI_TIPLERI, Malzeme


def _units() -> list[str]:
    with session() as s:
        return [d.name for d in s.exec(select(Definition).where(Definition.kind == 'birim', Definition.active == True)  # noqa: E712
                                       .order_by(Definition.sort))] or ['Adet']


def _vat_rates() -> dict[int, str]:
    with session() as s:
        rates = {int(d.value): d.name for d in s.exec(select(Definition).where(Definition.kind == 'kdv')
                                                      .order_by(Definition.sort)) if d.value is not None}
    return rates or {20: '%20'}


def _parse_date(text: str | None) -> date:
    try:
        return date.fromisoformat(text) if text else date.today()
    except ValueError:
        return date.today()


# ------------------------------------------------------------------ ortak diyaloglar
def movement_dialog(user: CurrentUser, on_done: Callable[[], None], malzeme_id: int | None = None,
                    tur: str = 'giris') -> None:
    from app.modules.cari import service as cari_service  # tedarikçi seçimi için
    depots = {d.id: d.ad for d in service.depots()}
    choosable = {k: v for k, v in HAREKET_TURLERI.items() if k not in ('uretim_giris', 'uretim_cikis', 'sayim')}
    with ui.dialog() as dlg, ui.card().classes('w-[560px] gap-2'):
        ui.label('Stok hareketi').classes('text-lg font-bold')
        f_tur = ui.select(choosable, label='Hareket türü', value=tur).props('outlined dense').classes('w-full')
        f_mal = ui.select(service.material_options(), label='Malzeme', value=malzeme_id, with_input=True) \
            .props('outlined dense').classes('w-full')
        stock_info = ui.label().classes('text-xs text-grey -mt-1')
        with ui.row().classes('w-full gap-2 no-wrap'):
            f_depo = ui.select(depots, label='Depo', value=next(iter(depots), None)).props('outlined dense') \
                .classes('flex-1')
            f_hedef = ui.select(depots, label='Hedef depo').props('outlined dense').classes('flex-1')
        with ui.row().classes('w-full gap-2 no-wrap'):
            f_miktar = ui.number('Miktar', min=0, format='%.3g').props('outlined dense').classes('flex-1')
            f_fiyat = ui.number('Birim maliyet (₺, KDV hariç)', min=0).props('outlined dense').classes('flex-1')
        with ui.row().classes('w-full gap-2 no-wrap'):
            f_tarih = ui.input('Tarih', value=date.today().isoformat()).props('outlined dense type=date') \
                .classes('flex-1')
            f_belge = ui.input('Belge no (fatura / irsaliye / iş)').props('outlined dense').classes('flex-1')
        f_cari = ui.select(cari_service.options('tedarikci'), label='Tedarikçi / cari', with_input=True,
                           clearable=True).props('outlined dense').classes('w-full')
        f_acik = ui.input('Açıklama').props('outlined dense').classes('w-full')

        def update_visibility() -> None:
            t = f_tur.value
            f_hedef.set_visibility(t == 'transfer')
            f_fiyat.set_visibility(t in ('giris', 'iade', 'acilis'))
            f_cari.set_visibility(t in ('giris', 'iade'))
            m = service.get(f_mal.value) if f_mal.value else None
            if m:
                q = service.quantity(m.id, f_depo.value) if f_depo.value else 0
                stock_info.text = f'Bu depodaki stok: {sayi(q, 3)} {m.birim} · Ortalama maliyet: {para(m.maliyet)}'
                if f_fiyat.value in (None, 0) and m.alis_fiyati:
                    f_fiyat.value = m.alis_fiyati
            else:
                stock_info.text = ''

        for el in (f_tur, f_mal, f_depo):
            el.on_value_change(update_visibility)
        update_visibility()

        def save() -> None:
            if not f_mal.value or not f_depo.value:
                ui.notify('Malzeme ve depo seçin.', type='negative')
                return
            ok = run_safely(service.add_movement, tur=f_tur.value, malzeme_id=f_mal.value, depo_id=f_depo.value,
                            miktar=float(f_miktar.value or 0), user=user, hedef_depo_id=f_hedef.value,
                            birim_maliyet=float(f_fiyat.value or 0), tarih=_parse_date(f_tarih.value),
                            belge_no=f_belge.value or '', cari_id=f_cari.value, aciklama=f_acik.value or '',
                            success='Hareket kaydedildi.')
            if ok:
                dlg.close()
                on_done()

        with ui.row().classes('w-full justify-end'):
            ui.button('Vazgeç', on_click=dlg.close).props('flat')
            ui.button('Kaydet', icon='save', on_click=save).props('unelevated')
    dlg.open()


def produce_dialog(user: CurrentUser, m: Malzeme, on_done: Callable[[], None]) -> None:
    depots = {d.id: d.ad for d in service.depots()}
    with ui.dialog() as dlg, ui.card().classes('w-[480px] gap-2'):
        ui.label(f'Üretim girişi: {m.ad}').classes('text-lg font-bold')
        ui.label('Reçetedeki bileşenler kaynak depodan düşülür, mamul hedef depoya eklenir.').classes('text-grey')
        adet = ui.number(f'Üretilen miktar ({m.birim})', value=1, min=0).props('outlined dense').classes('w-full')
        src = ui.select(depots, label='Bileşenlerin alınacağı depo', value=next(iter(depots), None)) \
            .props('outlined dense').classes('w-full')
        dst = ui.select(depots, label='Mamulün gireceği depo', value=list(depots)[-1] if depots else None) \
            .props('outlined dense').classes('w-full')
        note = ui.input('Açıklama (ör. iş no)').props('outlined dense').classes('w-full')

        def save() -> None:
            if run_safely(service.produce, m.id, float(adet.value or 0), src.value, dst.value, user,
                          note.value or '', success='Üretim kaydedildi.'):
                dlg.close()
                on_done()

        with ui.row().classes('w-full justify-end'):
            ui.button('Vazgeç', on_click=dlg.close).props('flat')
            ui.button('Üret', icon='precision_manufacturing', on_click=save).props('unelevated')
    dlg.open()


# ------------------------------------------------------------------ malzeme formu
def material_form(m: Malzeme | None) -> dict:
    m = m or Malzeme(kod='', ad='')
    cats = service.category_paths()
    units = _units()
    if m.birim and m.birim not in units:
        units.append(m.birim)
    f: dict = {}
    with ui.grid(columns='repeat(auto-fill, minmax(220px, 1fr))').classes('w-full gap-3'):
        f['kod'] = ui.input('Kod (boş bırakılırsa otomatik)', value=m.kod).props('outlined dense')
        if m.id:
            f['kod'].disable()
        f['ad'] = ui.input('Malzeme adı *', value=m.ad).props('outlined dense').classes('col-span-2')
        f['kategori_id'] = ui.select(cats, label='Kategori', value=m.kategori_id, with_input=True) \
            .props('outlined dense').classes('col-span-2')
        f['birim'] = ui.select(units, label='Birim', value=m.birim).props('outlined dense')
        f['marka'] = ui.input('Marka / model / ölçü', value=m.marka).props('outlined dense')
        f['ral'] = ui.input('RAL kodu (boya)', value=m.ral).props('outlined dense')
        f['barkod'] = ui.input('Barkod', value=m.barkod).props('outlined dense')
        f['alis_fiyati'] = ui.number('Alış fiyatı (₺)', value=m.alis_fiyati, min=0).props('outlined dense')
        f['satis_fiyati'] = ui.number('Satış fiyatı (₺)', value=m.satis_fiyati, min=0).props('outlined dense')
        f['kdv'] = ui.select(_vat_rates(), label='KDV', value=m.kdv).props('outlined dense')
        f['min_stok'] = ui.number('Minimum stok', value=m.min_stok, min=0).props('outlined dense')
        f['raf'] = ui.input('Raf / yer', value=m.raf).props('outlined dense')
        f['aktif'] = ui.switch('Aktif', value=m.aktif)
    f['notlar'] = ui.textarea('Notlar', value=m.notlar).props('outlined dense autogrow').classes('w-full')
    return f


def _material_rows() -> list[dict]:
    lv = service.levels()
    paths = service.category_paths()
    tops = {c.id: (c.ust_id or c.id) for c in service.categories()}
    rows = []
    for m in service.list_materials():
        qty = round(sum(lv.get(m.id, {}).values()), 3)
        top = tops.get(m.kategori_id)
        crit = m.min_stok > 0 and qty < m.min_stok
        rows.append({
            'id': m.id, 'kod': m.kod, 'ad': m.ad, 'kategori': paths.get(m.kategori_id, '—'),
            'ana_kategori': paths.get(top, '—') if top else '—', 'birim': m.birim, 'stok': qty,
            'min_stok': m.min_stok or None, 'durum': 'Kritik' if crit else ('Pasif' if not m.aktif else 'Normal'),
            'maliyet': round(m.maliyet, 2), 'deger': round(max(qty, 0) * m.maliyet, 2), 'ral': m.ral,
            'raf': m.raf, 'kritik': crit, 'aktif': m.aktif,
        })
    return rows


def _movement_rows(malzeme_id: int | None = None) -> list[dict]:
    mats = {m.id: m for m in service.list_materials()}
    deps = {d.id: d.ad for d in service.depots(False)}
    rows = []
    for h in service.movements(malzeme_id):
        m = mats.get(h.malzeme_id)
        rows.append({'id': h.id, 'grup': h.grup, 'tarih': tarih(h.tarih), 'tarih_iso': h.tarih.isoformat(),
                     'tur': HAREKET_TURLERI.get(h.tur, h.tur), 'kod': m.kod if m else '', 'malzeme': m.ad if m else '',
                     'depo': deps.get(h.depo_id, ''), 'miktar': h.miktar, 'birim': m.birim if m else '',
                     'maliyet': h.birim_maliyet, 'tutar': round(h.miktar * h.birim_maliyet, 2),
                     'belge': h.belge_no, 'aciklama': h.aciklama, 'kullanici': h.kullanici})
    return rows


MOVEMENT_COLS = [
    Col('tarih', 'Tarih', width=105), Col('tur', 'Tür', width=170), Col('kod', 'Kod', width=90),
    Col('malzeme', 'Malzeme', flex=2), Col('depo', 'Depo'), Col('miktar', 'Miktar', 'number', width=100),
    Col('birim', 'Birim', width=80), Col('maliyet', 'Birim maliyet', 'money', width=130),
    Col('tutar', 'Tutar', 'money', width=130, total=True), Col('belge', 'Belge no'),
    Col('aciklama', 'Açıklama', flex=2), Col('kullanici', 'Kullanıcı', width=110),
]


def register() -> None:
    # -------------------------------------------------------------- malzeme listesi
    @secure_page('/stok', 'Malzemeler', permission='stok.goruntule', module_id='stok')
    def liste(user: CurrentUser) -> None:
        header = page_header('Malzemeler', 'Stok kartları, anlık stok ve değer')
        grid: DataGrid | None = None
        with header:
            with ui.row().classes('gap-2'):
                if user.can('stok.ekle'):
                    ui.button('Stok hareketi', icon='swap_vert',
                              on_click=lambda: movement_dialog(user, lambda: grid.refresh())).props('outline')
                    ui.button('Yeni malzeme', icon='add', on_click=lambda: ui.navigate.to('/stok/yeni')) \
                        .props('unelevated')
        grid = DataGrid([
            Col('kod', 'Kod', width=95), Col('ad', 'Malzeme', flex=3), Col('kategori', 'Kategori', flex=2),
            Col('ana_kategori', 'Ana kategori', hide=True), Col('birim', 'Birim', width=85),
            Col('stok', 'Stok', 'number', width=100), Col('min_stok', 'Min.', 'number', width=85),
            Col('durum', 'Durum', width=95), Col('maliyet', 'Ort. maliyet', 'money', width=130),
            Col('deger', 'Stok değeri', 'money', width=140, total=True), Col('ral', 'RAL', width=90),
            Col('raf', 'Raf', width=90),
        ], _material_rows, on_open=lambda r: ui.navigate.to(f'/stok/malzeme/{r["id"]}'),
            groupable={'ana_kategori': 'Ana kategori', 'kategori': 'Kategori', 'durum': 'Durum', 'birim': 'Birim'},
            default_group='ana_kategori', filename='malzemeler',
            row_class='p => p.data && p.data.kritik ? "vt-row-warn" : (p.data && p.data.aktif === false ? "vt-row-muted" : "")')

    @secure_page('/stok/yeni', 'Yeni malzeme', permission='stok.ekle', module_id='stok')
    def yeni(user: CurrentUser) -> None:
        page_header('Yeni malzeme')
        with ui.card().classes('w-full max-w-[1100px]'):
            f = material_form(None)

            def save() -> None:
                m = run_safely(service.save_material, {k: el.value for k, el in f.items()}, user,
                               success='Malzeme kaydedildi.')
                if m:
                    ui.navigate.to(f'/stok/malzeme/{m.id}')

            with ui.row().classes('w-full justify-end'):
                ui.button('Vazgeç', on_click=lambda: ui.navigate.to('/stok')).props('flat')
                ui.button('Kaydet', icon='save', on_click=save).props('unelevated')

    # -------------------------------------------------------------- malzeme kartı
    @secure_page('/stok/malzeme/{malzeme_id}', 'Malzeme kartı', permission='stok.goruntule', module_id='stok')
    def kart(user: CurrentUser, malzeme_id: int) -> None:
        m = service.get(malzeme_id)
        if m is None:
            ui.label('Malzeme bulunamadı.')
            return
        tip = service.category_tip(m.kategori_id)
        header = page_header(f'{m.kod} · {m.ad}', f'{service.category_paths().get(m.kategori_id, "Kategorisiz")} · '
                                                  f'{KATEGORI_TIPLERI.get(tip, "")}')
        can_edit = user.can('stok.duzenle')
        can_move = user.can('stok.ekle')

        @ui.refreshable
        def stock_summary() -> None:
            lv = service.levels().get(m.id, {})
            deps = service.depots(False)
            total = sum(lv.values())
            fresh = service.get(m.id)
            with ui.row().classes('w-full gap-4'):
                for title, value in [('Toplam stok', f'{sayi(total, 3)} {m.birim}'),
                                     ('Ortalama maliyet', para(fresh.maliyet)),
                                     ('Stok değeri', para(max(total, 0) * fresh.maliyet))]:
                    with ui.card().classes('min-w-[200px] flex-1'):
                        ui.label(title).classes('vt-card-title')
                        ui.label(value).classes('text-2xl font-bold')
                with ui.card().classes('min-w-[260px] flex-[2]'):
                    ui.label('Depolara göre').classes('vt-card-title')
                    for d in deps:
                        if lv.get(d.id):
                            with ui.row().classes('w-full justify-between'):
                                ui.label(d.ad)
                                ui.label(f'{sayi(lv[d.id], 3)} {m.birim}').classes('font-semibold')
                    if not any(lv.values()):
                        ui.label('Stok yok').classes('text-grey')

        def after_move() -> None:
            stock_summary.refresh()
            moves.refresh()

        with header:
            with ui.row().classes('gap-2'):
                ui.button('Listeye dön', icon='arrow_back', on_click=lambda: ui.navigate.to('/stok')).props('flat')
                if can_move:
                    ui.button('Stok hareketi', icon='swap_vert',
                              on_click=lambda: movement_dialog(user, after_move, m.id)).props('outline')
                    if tip in ('mamul', 'yari_mamul'):
                        ui.button('Üretim girişi', icon='precision_manufacturing',
                                  on_click=lambda: produce_dialog(user, m, after_move)).props('unelevated')

        stock_summary()
        with ui.tabs().classes('w-full').props('align=left') as tabs:
            t_moves = ui.tab('Hareketler')
            t_info = ui.tab('Bilgiler')
            t_recipe = ui.tab('Reçete')
            t_files = ui.tab('Dosyalar / Fotoğraf')
            t_hist = ui.tab('Geçmiş')
        with ui.tab_panels(tabs, value=t_moves).classes('w-full bg-transparent'):
            with ui.tab_panel(t_moves):
                @ui.refreshable
                def moves() -> None:
                    rows = _movement_rows(m.id)
                    if not rows:
                        ui.label('Henüz hareket yok.').classes('text-grey')
                        return
                    cols = [{'name': c.field, 'label': c.title, 'field': c.field, 'align': 'left'}
                            for c in MOVEMENT_COLS if c.field not in ('kod', 'malzeme', 'kullanici')]
                    t = ui.table(columns=cols, rows=rows, row_key='id', pagination=15) \
                        .props('flat dense bordered').classes('w-full')
                    if can_edit:
                        t.add_slot('body-cell-aciklama', '''
                            <q-td :props="props">{{ props.value }}
                              <q-btn flat round dense size="sm" icon="undo" color="negative"
                                     @click="$parent.$emit('geri_al', props.row)"><q-tooltip>Hareketi geri al</q-tooltip></q-btn>
                            </q-td>''')
                        t.on('geri_al', lambda e: confirm(
                            'Hareketi geri al', 'Bu hareket (transfer/üretim ise bağlı satırlarıyla) silinecek.',
                            lambda: (run_safely(service.delete_movement_group, e.args['grup'], user,
                                                success='Hareket geri alındı.'), after_move())))
                moves()
            with ui.tab_panel(t_info):
                with ui.card().classes('w-full max-w-[1100px]'):
                    f = material_form(m)
                    if not can_edit:
                        for el in f.values():
                            el.disable()
                    else:
                        def save() -> None:
                            run_safely(service.save_material, {k: el.value for k, el in f.items() if k != 'kod'},
                                       user, m.id, success='Kaydedildi.')
                            stock_summary.refresh()
                        with ui.row().classes('w-full justify-end'):
                            ui.button('Kaydet', icon='save', on_click=save).props('unelevated')
            with ui.tab_panel(t_recipe):
                _recipe_panel(user, m, can_edit)
            with ui.tab_panel(t_files):
                attachments_panel('malzeme', m.id, user, can_edit)
            with ui.tab_panel(t_hist):
                history_panel('malzeme', m.id)

    # -------------------------------------------------------------- hareketler
    @secure_page('/stok/hareketler', 'Stok hareketleri', permission='stok.goruntule', module_id='stok')
    def hareketler(user: CurrentUser) -> None:
        header = page_header('Stok hareketleri', 'Tüm giriş, çıkış, transfer, üretim ve sayım kayıtları')
        grid: DataGrid | None = None
        if user.can('stok.ekle'):
            with header:
                ui.button('Yeni hareket', icon='add', on_click=lambda: movement_dialog(user, lambda: grid.refresh())) \
                    .props('unelevated')
        grid = DataGrid(MOVEMENT_COLS, _movement_rows,
                        on_open=lambda r: ui.navigate.to(f'/stok/malzeme/{service.get_by_code(r["kod"]).id}'),
                        groupable={'tur': 'Tür', 'depo': 'Depo', 'malzeme': 'Malzeme', 'tarih': 'Tarih'},
                        filename='stok_hareketleri')

    # -------------------------------------------------------------- sayım
    @secure_page('/stok/sayim', 'Stok sayımı', permission='stok.duzenle', module_id='stok')
    def sayim(user: CurrentUser) -> None:
        page_header('Stok sayımı', 'Depodaki fiili miktarları girin; farklar sayım düzeltmesi olarak işlenir')
        deps = {d.id: d.ad for d in service.depots()}
        depot = ui.select(deps, label='Depo', value=next(iter(deps), None)).props('outlined dense').classes('w-72')
        inputs: dict[int, ui.number] = {}

        @ui.refreshable
        def table() -> None:
            inputs.clear()
            if not depot.value:
                return
            lv = service.levels()
            paths = service.category_paths()
            with ui.card().classes('w-full max-w-[1000px] p-0'):
                with ui.grid(columns='90px 1fr 200px 110px 140px 90px').classes('w-full gap-0 items-center'):
                    for h in ('Kod', 'Malzeme', 'Kategori', 'Sistem', 'Sayılan', 'Fark'):
                        ui.label(h).classes('font-semibold p-2 border-b')
                    for m in service.list_materials(include_passive=False):
                        system_qty = lv.get(m.id, {}).get(depot.value, 0)
                        ui.label(m.kod).classes('px-2 text-sm')
                        ui.label(m.ad).classes('px-2')
                        ui.label(paths.get(m.kategori_id, '')).classes('px-2 text-xs text-grey')
                        ui.label(f'{sayi(system_qty, 3)} {m.birim}').classes('px-2 text-right')
                        inp = ui.number(placeholder='—', min=0).props('dense outlined').classes('px-2')
                        diff = ui.label().classes('px-2 text-right')
                        inp.on_value_change(lambda e, d=diff, q=system_qty: d.set_text(
                            '' if e.value is None else f'{e.value - q:+g}'))
                        inputs[m.id] = inp

        depot.on_value_change(table.refresh)
        table()

        def apply() -> None:
            counted = {mid: float(inp.value) for mid, inp in inputs.items() if inp.value is not None}
            if not counted:
                ui.notify('Sayılan miktar girilmedi.', type='warning')
                return
            n = run_safely(service.apply_count, depot.value, counted, user)
            if n is not None:
                ui.notify(f'Sayım işlendi: {n} kalem düzeltildi.', type='positive')
                table.refresh()

        ui.button('Sayımı işle', icon='fact_check', on_click=lambda: confirm(
            'Sayımı işle', 'Girilen miktarlar ile sistem stoğu arasındaki farklar düzeltme hareketi olarak yazılacak.',
            apply, 'İşle', danger=False)).props('unelevated').classes('mt-3')

    # -------------------------------------------------------------- kategori ve depolar
    @secure_page('/stok/tanimlar', 'Kategori ve depolar', permission='stok.duzenle', module_id='stok')
    def tanimlar(user: CurrentUser) -> None:
        page_header('Kategori ve depolar')
        with ui.row().classes('w-full gap-6 items-start'):
            with ui.card().classes('flex-1 min-w-[420px]'):
                ui.label('Kategoriler').classes('vt-card-title')
                _category_editor(user)
            with ui.card().classes('w-[420px]'):
                ui.label('Depolar').classes('vt-card-title')
                _depot_editor(user)


def _recipe_panel(user: CurrentUser, m: Malzeme, can_edit: bool) -> None:
    ui.label('Bu malzemenin 1 biriminde kullanılan bileşenler. Teklif maliyeti ve üretim girişi buradan hesaplanır.') \
        .classes('text-grey')

    @ui.refreshable
    def body() -> None:
        lines = service.recipe(m.id)
        total = 0.0
        with ui.card().classes('w-full max-w-[1000px] p-0'):
            with ui.grid(columns='90px 1fr 120px 130px 130px 1fr 50px').classes('w-full gap-0 items-center'):
                for h in ('Kod', 'Bileşen', 'Miktar', 'Birim maliyet', 'Tutar', 'Açıklama', ''):
                    ui.label(h).classes('font-semibold p-2 border-b')
                for line, b in lines:
                    cost = b.maliyet * line.miktar
                    total += cost
                    ui.label(b.kod).classes('px-2 text-sm')
                    ui.label(b.ad).classes('px-2')
                    ui.label(f'{sayi(line.miktar, 3)} {b.birim}').classes('px-2')
                    ui.label(para(b.maliyet)).classes('px-2')
                    ui.label(para(cost)).classes('px-2')
                    ui.label(line.aciklama).classes('px-2 text-sm')
                    if can_edit:
                        ui.button(icon='delete', on_click=lambda l=line: (
                            service.delete_recipe_line(l.id, user), body.refresh())) \
                            .props('flat round dense color=negative')
                    else:
                        ui.label()
        ui.label(f'Reçete birim maliyeti: {para(total)}').classes('font-bold mt-2')
        if can_edit:
            with ui.row().classes('items-center gap-2 mt-2'):
                options = {k: v for k, v in service.material_options().items() if k != m.id}
                comp = ui.select(options, label='Bileşen', with_input=True).props('outlined dense').classes('w-96')
                qty = ui.number('Miktar', min=0).props('outlined dense').classes('w-32')
                note = ui.input('Açıklama').props('outlined dense').classes('w-56')

                def add() -> None:
                    if not comp.value:
                        ui.notify('Bileşen seçin.', type='negative')
                        return
                    run_safely(service.save_recipe_line, m.id, comp.value, float(qty.value or 0),
                               note.value or '', user)
                    body.refresh()

                ui.button('Ekle', icon='add', on_click=add).props('unelevated')

    body()


def _category_editor(user: CurrentUser) -> None:
    @ui.refreshable
    def body() -> None:
        cats = service.categories()
        tops = [c for c in cats if not c.ust_id]
        top_opts = {c.id: c.ad for c in tops}
        for top in tops:
            with ui.expansion(f'{top.ad}  ·  {KATEGORI_TIPLERI.get(top.tip, top.tip)}', value=False) \
                    .classes('w-full').props('dense'):
                for c in [top] + [c for c in cats if c.ust_id == top.id]:
                    with ui.row().classes('w-full items-center gap-2 no-wrap' + ('' if c is top else ' pl-4')):
                        name = ui.input(value=c.ad).props('dense outlined').classes('flex-1')
                        tip = ui.select(KATEGORI_TIPLERI, value=c.tip).props('dense outlined').classes('w-36')
                        parent = ui.select({None: '(ana kategori)', **{k: v for k, v in top_opts.items() if k != c.id}},
                                           value=c.ust_id).props('dense outlined').classes('w-44')
                        ui.button(icon='save', on_click=lambda c=c, n=name, t=tip, p=parent: (
                            run_safely(service.save_category, c.id, n.value or '', t.value, p.value, user,
                                       success='Kaydedildi.'), body.refresh())).props('flat round dense')
        with ui.row().classes('items-center gap-2 mt-3'):
            name = ui.input('Yeni kategori').props('dense outlined').classes('w-56')
            parent = ui.select({None: '(ana kategori)', **top_opts}, value=None, label='Üst kategori') \
                .props('dense outlined').classes('w-48')

            def add() -> None:
                tip = next((c.tip for c in tops if c.id == parent.value), 'diger')
                if run_safely(service.save_category, None, name.value or '', tip, parent.value, user,
                              success='Kategori eklendi.'):
                    body.refresh()

            ui.button('Ekle', icon='add', on_click=add).props('unelevated')

    body()


def _depot_editor(user: CurrentUser) -> None:
    @ui.refreshable
    def body() -> None:
        for d in service.depots(False):
            with ui.row().classes('w-full items-center gap-2 no-wrap'):
                name = ui.input(value=d.ad).props('dense outlined').classes('flex-1')
                active = ui.switch(value=d.aktif).tooltip('Aktif')
                ui.button(icon='save', on_click=lambda d=d, n=name, a=active: (
                    run_safely(service.save_depot, d.id, n.value or '', d.aciklama, a.value, user,
                               success='Kaydedildi.'), body.refresh())).props('flat round dense')
        with ui.row().classes('items-center gap-2 mt-3'):
            name = ui.input('Yeni depo').props('dense outlined').classes('flex-1')

            def add() -> None:
                if run_safely(service.save_depot, None, name.value or '', '', True, user, success='Depo eklendi.'):
                    body.refresh()

            ui.button('Ekle', icon='add', on_click=add).props('unelevated')

    body()
