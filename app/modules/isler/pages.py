"""İşler / üretim ekranları: liste, kanban, takvim, iş kartı, ayarlar."""
from __future__ import annotations

import calendar
from datetime import date

from nicegui import ui

from app.core import settings
from app.core.formatting import para, sayi, tarih, tarih_saat
from app.core.permissions import CurrentUser
from app.core.ui.grid import Col, DataGrid
from app.core.ui.layout import page_header, secure_page
from app.core.ui.widgets import attachments_panel, confirm, history_panel, run_safely

from . import service
from .models import BEKLEMEDE, GIDER_TURLERI, IPTAL, IS_TURLERI, ONCELIKLER, IsGider, IsIscilik, IsKaydi

ONCELIK_RENK = {'dusuk': 'grey', 'normal': 'blue-grey', 'yuksek': 'orange', 'acil': 'negative'}
AYLAR = ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim',
         'Kasım', 'Aralık']
GUNLER = ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz']

CSS = '''
  .vt-kanban-col { background: color-mix(in srgb, currentColor 5%, transparent); border-radius: 8px;
                   min-width: 250px; width: 250px; min-height: 60vh; }
  .vt-kanban-col.vt-over { outline: 2px dashed var(--vt-accent); }
  .vt-kanban-card { cursor: grab; }
  .vt-late { border-left: 4px solid #c62828; }
  .vt-cal-cell { min-height: 108px; border: 1px solid rgba(128,128,128,.25); padding: 4px; }
  .vt-cal-today { background: color-mix(in srgb, var(--vt-accent) 14%, transparent); }
'''


def _css() -> None:
    ui.add_css(CSS)


def _date(text: str | None) -> date | None:
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


def status_color(j: IsKaydi) -> str:
    if j.durum == IPTAL:
        return 'grey'
    if j.durum == BEKLEMEDE:
        return 'warning'
    if j.durum == service.done_status():
        return 'positive'
    return 'negative' if service.is_late(j) else 'info'


def _rows() -> list[dict]:
    costs = service.costs_by_id()
    rows = []
    for j in service.list_all():
        c = costs.get(j.id)
        rows.append({
            'id': j.id, 'no': j.no, 'ad': j.ad, 'musteri': j.musteri or '—', 'tur': IS_TURLERI.get(j.tur, j.tur),
            'durum': j.durum, 'oncelik': ONCELIKLER.get(j.oncelik, j.oncelik), 'sorumlu': j.sorumlu or '—',
            'baslangic': tarih(j.baslangic), 'teslim': tarih(j.teslim), 'ay': j.teslim.strftime('%Y-%m') if j.teslim else '—',
            'tutar': c.gelir if c else 0, 'maliyet': c.toplam if c else 0, 'kar': c.kar if c else 0,
            'gecikti': service.is_late(j), 'acik': service.is_open(j),
        })
    return rows


# ------------------------------------------------------------------ iş formu
def job_form(j: IsKaydi | None) -> dict:
    from app.modules.cari import service as cari_service
    j = j or IsKaydi(no='', ad='')
    f: dict = {}
    with ui.grid(columns='repeat(auto-fill, minmax(240px, 1fr))').classes('w-full gap-3'):
        f['ad'] = ui.input('İş adı *', value=j.ad).props('outlined dense').classes('col-span-2')
        f['tur'] = ui.select(IS_TURLERI, label='İş türü', value=j.tur).props('outlined dense')
        f['oncelik'] = ui.select(ONCELIKLER, label='Öncelik', value=j.oncelik).props('outlined dense')
        f['cari_id'] = ui.select(cari_service.options('musteri'), label='Müşteri (cari)', value=j.cari_id,
                                 with_input=True, clearable=True).props('outlined dense').classes('col-span-2')
        f['musteri'] = ui.input('Müşteri adı (cari yoksa)', value=j.musteri).props('outlined dense')
        f['sorumlu'] = ui.input('Sorumlu', value=j.sorumlu).props('outlined dense')
        f['adres'] = ui.input('Adres / lokasyon', value=j.adres).props('outlined dense').classes('col-span-2')
        f['baslangic'] = ui.input('Başlangıç', value=j.baslangic.isoformat() if j.baslangic else '') \
            .props('outlined dense type=date stack-label')
        f['teslim'] = ui.input('Planlanan teslim', value=j.teslim.isoformat() if j.teslim else '') \
            .props('outlined dense type=date stack-label')
        f['tutar'] = ui.number('Satış tutarı (₺, KDV hariç)', value=j.tutar, min=0).props('outlined dense')
    with ui.column().classes('w-full gap-2') as fason:
        ui.label('Fason boya bilgileri').classes('vt-card-title mt-2')
        with ui.grid(columns='repeat(auto-fill, minmax(180px, 1fr))').classes('w-full gap-3'):
            f['parca_adedi'] = ui.number('Parça adedi', value=j.parca_adedi, min=0).props('outlined dense')
            f['boya_m2'] = ui.number('Boyanacak alan (m²)', value=j.boya_m2, min=0).props('outlined dense')
            f['ral'] = ui.input('RAL rengi', value=j.ral).props('outlined dense')
            f['parca_giris'] = ui.input('Parça giriş', value=j.parca_giris.isoformat() if j.parca_giris else '') \
                .props('outlined dense type=date stack-label')
            f['parca_cikis'] = ui.input('Parça çıkış', value=j.parca_cikis.isoformat() if j.parca_cikis else '') \
                .props('outlined dense type=date stack-label')
    fason.bind_visibility_from(f['tur'], 'value', lambda v: v == 'fason_boya')
    f['aciklama'] = ui.textarea('Açıklama', value=j.aciklama).props('outlined dense autogrow').classes('w-full')
    return f


def form_values(f: dict) -> dict:
    out = {}
    for k, el in f.items():
        v = el.value
        if k in ('baslangic', 'teslim', 'parca_giris', 'parca_cikis'):
            v = _date(v)
        out[k] = v
    return out


# ------------------------------------------------------------------ görünümler
def kanban(user: CurrentUser) -> None:
    can_edit = user.can('isler.duzenle')
    state = {'dragged': None}

    @ui.refreshable
    def board() -> None:
        jobs = service.list_all()
        costs = service.costs_by_id()
        done = service.done_status()
        columns = service.flow() + [BEKLEMEDE]
        with ui.row().classes('w-full no-wrap gap-3 overflow-x-auto pb-2 items-start'):
            for status in columns:
                items = sorted([j for j in jobs if j.durum == status], key=lambda j: (j.sira, -(j.id or 0)))
                extra = 0
                if status == done:
                    items = sorted(items, key=lambda j: j.bitis or date.min, reverse=True)
                    extra = max(0, len(items) - 15)
                    items = items[:15]
                col = ui.column().classes('vt-kanban-col p-2 gap-2')
                with col:
                    with ui.row().classes('w-full items-center justify-between'):
                        ui.label(status).classes('font-semibold')
                        ui.badge(str(len(items) + extra), color='grey-7')
                    for j in items:
                        _card(j, costs.get(j.id), can_edit, state)
                    if extra:
                        ui.label(f'+{extra} eski iş (listede)').classes('text-xs text-grey')
                if can_edit:
                    col.on('dragover.prevent', lambda _e, c=col: c.classes(add='vt-over'))
                    col.on('dragleave', lambda _e, c=col: c.classes(remove='vt-over'))
                    col.on('drop', lambda _e, s=status, c=col: drop(s, c))

    def drop(status: str, col: ui.column) -> None:
        col.classes(remove='vt-over')
        is_id = state['dragged']
        state['dragged'] = None
        if is_id is None:
            return
        j = service.get(is_id)
        if j and j.durum != status:
            run_safely(service.set_status, is_id, status, user, success=f'{j.no} → {status}')
            board.refresh()

    if can_edit:
        ui.label('Kartları sürükleyip başka sütuna bırakarak durumunu değiştirebilirsiniz.') \
            .classes('text-xs text-grey')
    board()


def _card(j: IsKaydi, c: service.Maliyet | None, can_edit: bool, state: dict) -> None:
    late = service.is_late(j)
    card = ui.card().classes('w-full p-2 gap-1 vt-kanban-card' + (' vt-late' if late else '')).tight()
    with card:
        with ui.column().classes('w-full gap-0 p-1'):
            with ui.row().classes('w-full items-center justify-between no-wrap'):
                ui.label(j.no).classes('text-xs text-grey')
                if j.oncelik in ('yuksek', 'acil'):
                    ui.badge(ONCELIKLER[j.oncelik], color=ONCELIK_RENK[j.oncelik]).props('outline')
            ui.label(j.ad).classes('font-medium leading-tight')
            ui.label(j.musteri or '—').classes('text-xs')
            with ui.row().classes('w-full items-center justify-between no-wrap mt-1'):
                ui.label(IS_TURLERI.get(j.tur, j.tur)).classes('text-xs text-grey truncate')
                if j.teslim:
                    ui.label(tarih(j.teslim)).classes('text-xs ' + ('text-negative font-bold' if late else 'text-grey'))
            if j.tur == 'fason_boya' and (j.ral or j.boya_m2):
                ui.label(' · '.join(x for x in (f'RAL {j.ral}' if j.ral else '',
                                                 f'{sayi(j.boya_m2, 1)} m²' if j.boya_m2 else '') if x)) \
                    .classes('text-xs')
    card.on('click', lambda: ui.navigate.to(f'/isler/{j.id}'))
    if can_edit:
        card.props('draggable')
        card.on('dragstart', lambda: state.update(dragged=j.id))


def calendar_view() -> None:
    today = date.today()
    state = {'y': today.year, 'm': today.month}

    @ui.refreshable
    def month() -> None:
        y, m = state['y'], state['m']
        jobs = [j for j in service.list_all() if j.durum != IPTAL]
        by_day: dict[date, list[tuple[IsKaydi, str]]] = {}
        for j in jobs:
            if j.teslim:
                by_day.setdefault(j.teslim, []).append((j, 'teslim'))
            if j.baslangic and j.baslangic != j.teslim and service.is_open(j):
                by_day.setdefault(j.baslangic, []).append((j, 'baslangic'))
        with ui.row().classes('w-full items-center gap-2'):
            ui.button(icon='chevron_left', on_click=lambda: shift(-1)).props('flat round dense')
            ui.label(f'{AYLAR[m - 1]} {y}').classes('text-lg font-semibold w-40 text-center')
            ui.button(icon='chevron_right', on_click=lambda: shift(1)).props('flat round dense')
            ui.button('Bugün', on_click=lambda: (state.update(y=today.year, m=today.month), month.refresh())) \
                .props('flat dense')
            ui.space()
            with ui.row().classes('items-center gap-3 text-xs'):
                ui.badge('Teslim', color='info')
                ui.badge('Gecikmiş', color='negative')
                ui.badge('Teslim edildi', color='positive')
                ui.badge('Başlangıç', color='grey-6').props('outline')
        with ui.grid(columns=7).classes('w-full gap-0'):
            for g in GUNLER:
                ui.label(g).classes('text-xs font-semibold text-center py-1')
            for week in calendar.Calendar().monthdatescalendar(y, m):
                for d in week:
                    cls = 'vt-cal-cell' + (' vt-cal-today' if d == today else '')
                    with ui.column().classes(cls + ('' if d.month == m else ' opacity-40')).style('gap:2px'):
                        ui.label(str(d.day)).classes('text-xs font-semibold')
                        for j, kind in by_day.get(d, [])[:5]:
                            color = status_color(j) if kind == 'teslim' else 'grey-6'
                            chip = ui.badge(f'{j.no[-3:]} {j.ad}', color=color) \
                                .classes('w-full truncate cursor-pointer text-left')
                            if kind == 'baslangic':
                                chip.props('outline')
                            chip.tooltip(f'{j.no} · {j.ad} · {j.musteri} · {j.durum}')
                            chip.on('click', lambda j=j: ui.navigate.to(f'/isler/{j.id}'))
                        if len(by_day.get(d, [])) > 5:
                            ui.label(f'+{len(by_day[d]) - 5}').classes('text-xs text-grey')

    def shift(delta: int) -> None:
        m = state['m'] + delta
        state['y'] += (m - 1) // 12
        state['m'] = (m - 1) % 12 + 1
        month.refresh()

    month()


# ------------------------------------------------------------------ iş kartı parçaları
def _cost_summary(is_id: int) -> None:
    c = service.cost(is_id)
    with ui.row().classes('w-full gap-3'):
        for title, value, cls in (('Satış (KDV hariç)', c.gelir, ''), ('Malzeme', c.malzeme, ''),
                                  ('İşçilik', c.iscilik, ''), ('Diğer giderler', c.diger, ''),
                                  ('Toplam maliyet', c.toplam, 'font-bold'),
                                  ('Kâr', c.kar, 'text-positive' if c.kar >= 0 else 'text-negative')):
            with ui.card().classes('flex-1 min-w-[150px] p-3'):
                ui.label(title).classes('vt-card-title')
                ui.label(para(value)).classes(f'text-xl {cls}')
                if title == 'Kâr' and c.marj is not None:
                    ui.label(f'Marj %{sayi(c.marj, 1)}').classes('text-xs text-grey')


def _simple_table(columns: list[tuple[str, str, str]], rows: list[dict], on_delete=None) -> None:  # noqa: ANN001
    cols = [{'name': n, 'label': lbl, 'field': n, 'align': a} for n, lbl, a in columns]
    if on_delete:
        cols.append({'name': 'sil', 'label': '', 'field': 'id', 'align': 'right'})
    table = ui.table(columns=cols, rows=rows, row_key='id').props('flat bordered dense').classes('w-full')
    if on_delete:
        table.add_slot('body-cell-sil', '''
            <q-td :props="props" auto-width>
              <q-btn flat round dense size="sm" icon="delete" color="negative"
                     @click="() => $parent.$emit('sil', props.row)" />
            </q-td>''')
        table.on('sil', lambda e: on_delete(e.args))


def materials_panel(user: CurrentUser, j: IsKaydi, on_change) -> None:  # noqa: ANN001
    from app.modules.stok import service as stok
    can_edit = user.can('isler.duzenle') and user.can('stok.ekle')
    mats = {m.id: m for m in stok.list_materials()}
    depots = {d.id: d.ad for d in stok.depots(False)}
    rows = []
    for r in service.consumptions(j.id):
        m = mats.get(r.malzeme_id)
        rows.append({'id': r.id, 'tarih': tarih(r.tarih), 'malzeme': f'{m.kod} · {m.ad}' if m else '?',
                     'depo': depots.get(r.depo_id, ''), 'miktar': f'{sayi(r.miktar, 3)} {m.birim if m else ""}',
                     'birim': para(r.birim_maliyet), 'tutar': para(r.miktar * r.birim_maliyet),
                     'aciklama': r.aciklama})
    with ui.row().classes('w-full items-center'):
        ui.label('Harcanan malzemeler').classes('text-lg font-semibold')
        ui.space()
        if can_edit:
            if service.offer_materials(j.id):
                ui.button('Teklifteki malzemeleri düş', icon='playlist_add_check',
                          on_click=lambda: offer_dialog(user, j, on_change)).props('flat')
            ui.button('Malzeme harca', icon='remove_circle_outline',
                      on_click=lambda: consumption_dialog(user, j, on_change)).props('unelevated')
    if not rows:
        ui.label('Bu işe henüz stoktan malzeme harcanmadı. Harcanan malzeme stoktan otomatik düşülür.') \
            .classes('text-grey text-sm')
        return

    def remove(row: dict) -> None:
        confirm('Sarfı geri al', f'{row["malzeme"]} ({row["miktar"]}) stoğa geri eklensin mi?',
                lambda: (run_safely(service.remove_consumption, row['id'], user, success='Stoğa geri alındı.'),
                         on_change()), yes_label='Geri al')

    _simple_table([('tarih', 'Tarih', 'left'), ('malzeme', 'Malzeme', 'left'), ('depo', 'Depo', 'left'),
                   ('miktar', 'Miktar', 'right'), ('birim', 'Birim maliyet', 'right'),
                   ('tutar', 'Tutar', 'right'), ('aciklama', 'Açıklama', 'left')], rows,
                  remove if can_edit else None)


def consumption_dialog(user: CurrentUser, j: IsKaydi, on_done) -> None:  # noqa: ANN001
    from app.modules.stok import service as stok
    depots = {d.id: d.ad for d in stok.depots()}
    with ui.dialog() as dlg, ui.card().classes('w-[520px] gap-2'):
        ui.label(f'{j.no} · Malzeme harca').classes('text-lg font-bold')
        f_mal = ui.select(stok.material_options(), label='Malzeme', with_input=True).props('outlined dense') \
            .classes('w-full')
        f_depo = ui.select(depots, label='Depo', value=next(iter(depots), None)).props('outlined dense') \
            .classes('w-full')
        info = ui.label().classes('text-xs text-grey -mt-1')
        with ui.row().classes('w-full gap-2 no-wrap'):
            f_miktar = ui.number('Miktar', min=0).props('outlined dense').classes('flex-1')
            f_tarih = ui.input('Tarih', value=date.today().isoformat()).props('outlined dense type=date') \
                .classes('flex-1')
        f_acik = ui.input('Açıklama (ör. kesim, kaynak)').props('outlined dense').classes('w-full')

        def show() -> None:
            m = stok.get(f_mal.value) if f_mal.value else None
            if m and f_depo.value:
                info.text = (f'Depoda: {sayi(stok.quantity(m.id, f_depo.value), 3)} {m.birim} · '
                             f'Birim maliyet: {para(m.maliyet)}')
            else:
                info.text = ''

        f_mal.on_value_change(show)
        f_depo.on_value_change(show)

        def save() -> None:
            if not f_mal.value or not f_depo.value:
                ui.notify('Malzeme ve depo seçin.', type='negative')
                return
            if not f_miktar.value or f_miktar.value <= 0:
                ui.notify('Miktar girin.', type='negative')
                return
            ok = run_safely(service.add_consumption, j.id, f_mal.value, f_depo.value, float(f_miktar.value), user,
                            tarih=_date(f_tarih.value), aciklama=f_acik.value or '',
                            success='Malzeme stoktan düşüldü.')
            if ok:
                dlg.close()
                on_done()

        with ui.row().classes('w-full justify-end'):
            ui.button('Vazgeç', on_click=dlg.close).props('flat')
            ui.button('Stoktan düş', icon='save', on_click=save).props('unelevated')
    dlg.open()


def offer_dialog(user: CurrentUser, j: IsKaydi, on_done) -> None:  # noqa: ANN001
    from app.modules.stok import service as stok
    depots = {d.id: d.ad for d in stok.depots()}
    lines = service.offer_materials(j.id)
    with ui.dialog() as dlg, ui.card().classes('w-[560px] gap-2'):
        ui.label('Teklifteki malzemeleri stoktan düş').classes('text-lg font-bold')
        f_depo = ui.select(depots, label='Hangi depodan', value=next(iter(depots), None)) \
            .props('outlined dense').classes('w-full')

        @ui.refreshable
        def preview() -> None:
            rows = []
            for code, qty in lines:
                m = stok.get_by_code(code)
                have = stok.quantity(m.id, f_depo.value) if m and f_depo.value else 0
                rows.append({'id': code, 'kod': code, 'ad': m.ad if m else 'Tanımsız kod',
                             'gerek': f'{sayi(qty, 3)} {m.birim if m else ""}', 'var': sayi(have, 3),
                             'durum': '✓' if m and have + 1e-9 >= qty else '✗'})
            _simple_table([('kod', 'Kod', 'left'), ('ad', 'Malzeme', 'left'), ('gerek', 'Gereken', 'right'),
                           ('var', 'Depoda', 'right'), ('durum', '', 'center')], rows)

        preview()
        f_depo.on_value_change(preview.refresh)
        ui.label('Hepsi yeterliyse tek seferde düşülür; biri eksikse hiçbiri düşülmez.').classes('text-xs text-grey')

        def save() -> None:
            n = run_safely(service.consume_offer_materials, j.id, f_depo.value, user)
            if n:
                ui.notify(f'{n} malzeme stoktan düşüldü.', type='positive')
                dlg.close()
                on_done()

        with ui.row().classes('w-full justify-end'):
            ui.button('Vazgeç', on_click=dlg.close).props('flat')
            ui.button('Stoktan düş', icon='save', on_click=save).props('unelevated')
    dlg.open()


def labor_panel(user: CurrentUser, j: IsKaydi, on_change) -> None:  # noqa: ANN001
    can_edit = user.can('isler.duzenle')
    entries = service.labor(j.id)
    with ui.row().classes('w-full items-center mt-4'):
        ui.label('İşçilik').classes('text-lg font-semibold')
        ui.label(f'{sayi(sum(r.saat for r in entries), 1)} saat').classes('text-grey')
    if can_edit:
        names = sorted({r.personel for r in entries if r.personel})
        with ui.row().classes('w-full items-end gap-2'):
            f_kisi = ui.input('Personel', autocomplete=names).props('outlined dense').classes('w-48')
            f_saat = ui.number('Saat', min=0).props('outlined dense').classes('w-24')
            f_ucret = ui.number('Saat ücreti (₺)', min=0, value=settings.get('isler.saat_ucreti') or None) \
                .props('outlined dense').classes('w-36')
            f_tarih = ui.input('Tarih', value=date.today().isoformat()).props('outlined dense type=date') \
                .classes('w-40')
            f_acik = ui.input('Açıklama').props('outlined dense').classes('flex-1 min-w-[160px]')

            def add() -> None:
                if run_safely(service.add_labor, j.id, f_kisi.value, float(f_saat.value or 0),
                              float(f_ucret.value or 0), user, tarih=_date(f_tarih.value),
                              aciklama=f_acik.value or ''):
                    on_change()

            ui.button(icon='add', on_click=add).props('unelevated round')
    rows = [{'id': r.id, 'tarih': tarih(r.tarih), 'personel': r.personel, 'saat': sayi(r.saat, 1),
             'ucret': para(r.saat_ucreti), 'tutar': para(r.saat * r.saat_ucreti), 'aciklama': r.aciklama}
            for r in entries]
    if rows:
        _simple_table([('tarih', 'Tarih', 'left'), ('personel', 'Personel', 'left'), ('saat', 'Saat', 'right'),
                       ('ucret', 'Saat ücreti', 'right'), ('tutar', 'Tutar', 'right'),
                       ('aciklama', 'Açıklama', 'left')], rows,
                      (lambda row: (run_safely(service.delete_row, IsIscilik, row['id'], user), on_change()))
                      if can_edit else None)
    ui.label('Personel modülü (5. aşama) gelince puantajdan otomatik aktarılacak.').classes('text-xs text-grey')


def expense_panel(user: CurrentUser, j: IsKaydi, on_change) -> None:  # noqa: ANN001
    can_edit = user.can('isler.duzenle')
    entries = service.expenses(j.id)
    ui.label('Diğer giderler (yol, konaklama, taşeron…)').classes('text-lg font-semibold mt-4')
    if can_edit:
        with ui.row().classes('w-full items-end gap-2'):
            f_tur = ui.select(GIDER_TURLERI, label='Tür', value='Yol / Yakıt').props('outlined dense').classes('w-40')
            f_tutar = ui.number('Tutar (₺)', min=0).props('outlined dense').classes('w-36')
            f_tarih = ui.input('Tarih', value=date.today().isoformat()).props('outlined dense type=date') \
                .classes('w-40')
            f_acik = ui.input('Açıklama').props('outlined dense').classes('flex-1 min-w-[160px]')

            def add() -> None:
                if run_safely(service.add_expense, j.id, f_tur.value, float(f_tutar.value or 0), user,
                              tarih=_date(f_tarih.value), aciklama=f_acik.value or ''):
                    on_change()

            ui.button(icon='add', on_click=add).props('unelevated round')
    rows = [{'id': r.id, 'tarih': tarih(r.tarih), 'tur': r.tur, 'tutar': para(r.tutar), 'aciklama': r.aciklama}
            for r in entries]
    if rows:
        _simple_table([('tarih', 'Tarih', 'left'), ('tur', 'Tür', 'left'), ('tutar', 'Tutar', 'right'),
                       ('aciklama', 'Açıklama', 'left')], rows,
                      (lambda row: (run_safely(service.delete_row, IsGider, row['id'], user), on_change()))
                      if can_edit else None)


def journal_panel(user: CurrentUser, j: IsKaydi) -> None:
    @ui.refreshable
    def listing() -> None:
        items = service.notes(j.id)
        if not items:
            ui.label('Henüz not yok.').classes('text-grey')
        for n in items:
            with ui.card().classes('w-full max-w-[860px] p-3'):
                ui.label(f'{n.kullanici} · {tarih_saat(n.at)}').classes('text-xs text-grey')
                ui.label(n.metin).classes('whitespace-pre-wrap')

    if user.can('isler.duzenle'):
        box = ui.textarea(placeholder='Bugün yapılanlar, müşteri görüşmesi, sorunlar…') \
            .props('outlined dense autogrow').classes('w-full max-w-[860px]')

        def add() -> None:
            if run_safely(service.add_note, j.id, box.value or '', user):
                box.value = ''
                listing.refresh()

        ui.button('Not ekle', icon='add_comment', on_click=add).props('unelevated').classes('mb-2')
    listing()


def status_stepper(user: CurrentUser, j: IsKaydi) -> None:
    steps = service.flow()
    current = steps.index(j.durum) if j.durum in steps else -1
    can_edit = user.can('isler.duzenle')

    def go(target: str) -> None:
        run_safely(service.set_status, j.id, target, user, success=f'Durum: {target}')
        ui.navigate.reload()

    with ui.row().classes('w-full items-center gap-1 no-wrap overflow-x-auto py-1'):
        for i, s in enumerate(steps):
            done = current >= 0 and i <= current
            btn = ui.button(s, on_click=lambda s=s: go(s)).props(
                ('unelevated' if done else 'outline') + ' dense no-caps'
                + (' color=positive' if done and i < current else ' color=primary' if i == current else ' color=grey-7'))
            if not can_edit:
                btn.disable()
            if i < len(steps) - 1:
                ui.icon('chevron_right').classes('text-grey')
        ui.space()
        if can_edit:
            if j.durum != BEKLEMEDE:
                ui.button(BEKLEMEDE, icon='pause', on_click=lambda: go(BEKLEMEDE)).props('flat dense no-caps color=warning')
            if j.durum != IPTAL:
                ui.button(IPTAL, icon='block', on_click=lambda: go(IPTAL)).props('flat dense no-caps color=grey')


# ------------------------------------------------------------------ diğer modüllere katkılar
def cari_jobs_tab(user: CurrentUser, cari_id: int) -> None:
    jobs = service.list_all(cari_id=cari_id)
    if user.can('isler.ekle'):
        ui.button('Bu müşteriye yeni iş', icon='add',
                  on_click=lambda: ui.navigate.to(f'/isler/yeni?cari={cari_id}')).props('unelevated').classes('mb-2')
    if not jobs:
        ui.label('Bu cariye ait iş yok.').classes('text-grey')
        return
    costs = service.costs_by_id()
    rows = [{'id': j.id, 'no': j.no, 'ad': j.ad, 'durum': j.durum, 'teslim': tarih(j.teslim),
             'tutar': para(costs[j.id].gelir), 'kar': para(costs[j.id].kar)} for j in jobs]
    table = ui.table(columns=[
        {'name': 'no', 'label': 'No', 'field': 'no', 'align': 'left'},
        {'name': 'ad', 'label': 'İş', 'field': 'ad', 'align': 'left'},
        {'name': 'durum', 'label': 'Durum', 'field': 'durum', 'align': 'left'},
        {'name': 'teslim', 'label': 'Teslim', 'field': 'teslim', 'align': 'left'},
        {'name': 'tutar', 'label': 'Tutar', 'field': 'tutar', 'align': 'right'},
        {'name': 'kar', 'label': 'Kâr', 'field': 'kar', 'align': 'right'},
    ], rows=rows, row_key='id').props('flat bordered dense').classes('w-full max-w-[1000px] cursor-pointer')
    table.on('row-click', lambda e: ui.navigate.to(f'/isler/{e.args[1]["id"]}'))


def offer_menu(user: CurrentUser, teklif) -> None:  # noqa: ANN001
    """Teklif ekranındaki ⋮ menüsüne 'İşe dönüştür' / 'İşi aç' ekler."""
    existing = service.for_offer(teklif.id)
    if existing:
        ui.menu_item(f'İşi aç ({existing.no})', on_click=lambda: ui.navigate.to(f'/isler/{existing.id}'))
        return
    if teklif.kilitli or not user.can('isler.ekle'):
        return

    def convert() -> None:
        def go() -> None:
            j = run_safely(service.from_offer, teklif.id, user, success='İş açıldı.')
            if j:
                ui.navigate.to(f'/isler/{j.id}')
        confirm('İşe dönüştür', f'Teklif {teklif.gorunen_no} kabul edildi olarak işaretlenip iş açılsın mı?', go,
                yes_label='İş aç', danger=False)

    ui.menu_item('İşe dönüştür (kabul edildi)', on_click=convert)


# ------------------------------------------------------------------ sayfalar
def register() -> None:
    @secure_page('/isler', 'İşler / Üretim', permission='isler.goruntule', module_id='isler')
    def liste(user: CurrentUser) -> None:
        _css()
        header = page_header('İşler / Üretim', 'Sipariş → kesim → kaynak → boya → montaj → teslim')
        if user.can('isler.ekle'):
            with header:
                ui.button('Yeni iş', icon='add', on_click=lambda: ui.navigate.to('/isler/yeni')).props('unelevated')
        with ui.tabs().classes('w-full').props('align=left') as tabs:
            t_kanban = ui.tab('Pano', icon='view_kanban')
            t_list = ui.tab('Liste', icon='table_rows')
            t_cal = ui.tab('Takvim', icon='calendar_month')
        with ui.tab_panels(tabs, value=t_kanban).classes('w-full bg-transparent'):
            with ui.tab_panel(t_kanban).classes('p-0 pt-2'):
                kanban(user)
            with ui.tab_panel(t_list).classes('p-0 pt-2'):
                DataGrid([
                    Col('no', 'No', width=130), Col('ad', 'İş', flex=3), Col('musteri', 'Müşteri', flex=2),
                    Col('tur', 'Tür'), Col('durum', 'Durum'), Col('oncelik', 'Öncelik', width=100),
                    Col('sorumlu', 'Sorumlu', width=120), Col('baslangic', 'Başlangıç', width=110),
                    Col('teslim', 'Teslim', width=110), Col('tutar', 'Tutar', 'money', total=True),
                    Col('maliyet', 'Maliyet', 'money', total=True), Col('kar', 'Kâr', 'money', total=True),
                ], _rows, on_open=lambda r: ui.navigate.to(f'/isler/{r["id"]}'),
                    groupable={'durum': 'Durum', 'tur': 'Tür', 'musteri': 'Müşteri', 'sorumlu': 'Sorumlu',
                               'ay': 'Teslim ayı'}, filename='isler', height='calc(100vh - 300px)',
                    row_class='p => p.data && p.data.gecikti ? "vt-row-warn" : '
                              '(p.data && p.data.acik === false ? "vt-row-muted" : "")')
            with ui.tab_panel(t_cal).classes('p-0 pt-2'):
                calendar_view()

    @secure_page('/isler/yeni', 'Yeni iş', permission='isler.ekle', module_id='isler')
    def yeni(user: CurrentUser, cari: int | None = None) -> None:
        page_header('Yeni iş')
        with ui.card().classes('w-full max-w-[1100px]'):
            f = job_form(IsKaydi(no='', ad='', cari_id=cari, baslangic=date.today()))

            def save() -> None:
                j = run_safely(service.create, form_values(f), user, success='İş açıldı.')
                if j:
                    ui.navigate.to(f'/isler/{j.id}')

            with ui.row().classes('w-full justify-end'):
                ui.button('Vazgeç', on_click=lambda: ui.navigate.to('/isler')).props('flat')
                ui.button('Kaydet', icon='save', on_click=save).props('unelevated')

    @secure_page('/isler/ayarlar', 'İş ayarları', permission='isler.ayarlar', module_id='isler')
    def ayarlar(user: CurrentUser) -> None:
        page_header('İş ayarları')
        with ui.card().classes('w-full max-w-[760px] gap-3'):
            ui.label('Üretim akışı').classes('text-lg font-semibold')
            ui.label('Her satır bir adım. Son satır "teslim edildi" sayılır. Beklemede ve İptal her zaman vardır. '
                     'Adı değişen adımdaki işler eski adla kalır; önce o işleri taşıyın.').classes('text-sm text-grey')
            f_flow = ui.textarea(value='\n'.join(service.flow())).props('outlined autogrow').classes('w-full')
            f_wage = ui.number('Varsayılan saat ücreti (₺)', value=settings.get('isler.saat_ucreti') or 0, min=0) \
                .props('outlined dense').classes('w-64')
            f_days = ui.number('Teslimi yaklaşan uyarısı (gün)', value=settings.get('isler.yaklasan_gun') or 3,
                               min=0, format='%d').props('outlined dense').classes('w-64')

            def save() -> None:
                steps = [s.strip() for s in (f_flow.value or '').splitlines() if s.strip()]
                if len(steps) < 2:
                    ui.notify('En az iki adım gerekli.', type='negative')
                    return
                if {BEKLEMEDE, IPTAL} & set(steps):
                    ui.notify('Beklemede ve İptal akışa yazılmaz, otomatik eklenir.', type='negative')
                    return
                settings.set('isler.durumlar', steps, user)
                settings.set('isler.saat_ucreti', float(f_wage.value or 0), user)
                settings.set('isler.yaklasan_gun', int(f_days.value or 0), user)
                ui.notify('Kaydedildi.', type='positive')

            with ui.row().classes('w-full justify-end'):
                ui.button('Kaydet', icon='save', on_click=save).props('unelevated')

    @secure_page('/isler/{is_id}', 'İş kartı', permission='isler.goruntule', module_id='isler')
    def detay(user: CurrentUser, is_id: int) -> None:
        _css()
        j = service.get(is_id)
        if j is None:
            ui.label('İş bulunamadı.')
            return
        can_edit = user.can('isler.duzenle')
        header = page_header(j.ad, f'{j.no} · {j.musteri or "—"} · {IS_TURLERI.get(j.tur, j.tur)}')
        with header:
            with ui.row().classes('items-center gap-1'):
                ui.badge(j.durum + (' · gecikmiş' if service.is_late(j) else ''), color=status_color(j)) \
                    .classes('text-sm')
                if j.teklif_id:
                    from app.modules.teklif import service as teklif_service
                    t = teklif_service.get(j.teklif_id)
                    if t:
                        ui.button(f'Teklif {t.gorunen_no}', icon='request_quote',
                                  on_click=lambda: ui.navigate.to(f'/teklif/{t.id}')).props('flat no-caps')
                if j.cari_id:
                    ui.button('Cari kartı', icon='person',
                              on_click=lambda: ui.navigate.to(f'/cari/{j.cari_id}')).props('flat no-caps')
                if user.can('isler.sil'):
                    def delete() -> None:
                        def go() -> None:
                            if run_safely(service.delete, j.id, user, success='İş silindi.') is None:
                                if service.get(j.id) is None:
                                    ui.navigate.to('/isler')
                        confirm('İşi sil', f'{j.no} {j.ad} silinsin mi?', go)
                    ui.button(icon='delete', on_click=delete).props('flat round color=negative').tooltip('Sil')
                ui.button(icon='close', on_click=lambda: ui.navigate.to('/isler')).props('flat round') \
                    .tooltip('Listeye dön')
        status_stepper(user, j)

        with ui.tabs().classes('w-full').props('align=left') as tabs:
            t_cost = ui.tab('Maliyet ve kâr')
            t_info = ui.tab('Bilgiler')
            t_log = ui.tab('Günlük')
            t_files = ui.tab('Fotoğraf ve dosyalar')
            t_hist = ui.tab('Geçmiş')
        with ui.tab_panels(tabs, value=t_cost).classes('w-full bg-transparent'):
            with ui.tab_panel(t_cost):
                @ui.refreshable
                def cost_tab() -> None:
                    _cost_summary(j.id)
                    materials_panel(user, j, cost_tab.refresh)
                    labor_panel(user, j, cost_tab.refresh)
                    expense_panel(user, j, cost_tab.refresh)
                cost_tab()
            with ui.tab_panel(t_info):
                with ui.card().classes('w-full max-w-[1100px]'):
                    f = job_form(j)
                    if j.bitis:
                        ui.label(f'Teslim edildi: {tarih(j.bitis)}').classes('text-sm text-positive')
                    if not can_edit:
                        for el in f.values():
                            el.disable()
                    else:
                        def save() -> None:
                            if run_safely(service.update, j.id, form_values(f), user, success='Kaydedildi.'):
                                ui.navigate.reload()
                        with ui.row().classes('w-full justify-end'):
                            ui.button('Kaydet', icon='save', on_click=save).props('unelevated')
            with ui.tab_panel(t_log):
                journal_panel(user, j)
            with ui.tab_panel(t_files):
                ui.label('İş fotoğrafları, teslim tutanakları, çizimler.').classes('text-sm text-grey mb-2')
                attachments_panel('is', j.id, user, can_edit)
            with ui.tab_panel(t_hist):
                history_panel('is', j.id)
