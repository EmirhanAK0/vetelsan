"""Ortak liste bileşeni: AG Grid + hızlı arama + gruplama + alt toplam + Excel'e aktarma.

AG Grid'in satır gruplama özelliği ücretli sürümde olduğu için gruplama sunucu tarafında yapılır:
seçilen alana göre grup başlık satırları (adet ve toplamlarla) eklenir, başlığa tıklayınca grup açılıp kapanır.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from nicegui import ui

from ..export import to_xlsx

MONEY_FMT = ('p => (p.value === null || p.value === undefined || p.value === "") ? "" : '
             'Number(p.value).toLocaleString("tr-TR", {minimumFractionDigits: 2, maximumFractionDigits: 2}) + " ₺"')
NUMBER_FMT = ('p => (p.value === null || p.value === undefined || p.value === "") ? "" : '
              'Number(p.value).toLocaleString("tr-TR", {maximumFractionDigits: 3})')

LOCALE_TR = {
    'noRowsToShow': 'Kayıt yok', 'loadingOoo': 'Yükleniyor…', 'filterOoo': 'Filtrele…',
    'equals': 'Eşittir', 'notEqual': 'Eşit değil', 'contains': 'İçerir', 'notContains': 'İçermez',
    'startsWith': 'İle başlar', 'endsWith': 'İle biter', 'blank': 'Boş', 'notBlank': 'Boş değil',
    'lessThan': 'Küçüktür', 'greaterThan': 'Büyüktür', 'lessThanOrEqual': 'Küçük eşit',
    'greaterThanOrEqual': 'Büyük eşit', 'inRange': 'Arasında', 'inRangeStart': 'Başlangıç',
    'inRangeEnd': 'Bitiş', 'andCondition': 'VE', 'orCondition': 'VEYA', 'applyFilter': 'Uygula',
    'resetFilter': 'Sıfırla', 'clearFilter': 'Temizle', 'cancelFilter': 'Vazgeç', 'before': 'Önce',
    'after': 'Sonra', 'page': 'Sayfa', 'of': '/', 'to': '-', 'more': 'daha',
    'firstPage': 'İlk sayfa', 'lastPage': 'Son sayfa', 'nextPage': 'Sonraki', 'previousPage': 'Önceki',
    'pageSizeSelectorLabel': 'Sayfa boyutu:', 'sortAscending': 'Artan sırala', 'sortDescending': 'Azalan sırala',
    'columnFilter': 'Sütun filtresi', 'ariaFilterValue': 'Filtre değeri',
}


@dataclass
class Col:
    field: str
    title: str
    kind: str = 'text'  # text | money | number | date
    width: int | None = None
    flex: int | None = None
    hide: bool = False
    total: bool = False  # grup ve genel toplamda topla

    def coldef(self) -> dict:
        d: dict = {'field': self.field, 'headerName': self.title, 'hide': self.hide}
        if self.width:
            d['width'] = self.width
        else:
            d['flex'] = self.flex or 1
            d['minWidth'] = 90
        if self.kind == 'money':
            d.update({':valueFormatter': MONEY_FMT, 'type': 'rightAligned', 'filter': 'agNumberColumnFilter'})
        elif self.kind == 'number':
            d.update({':valueFormatter': NUMBER_FMT, 'type': 'rightAligned', 'filter': 'agNumberColumnFilter'})
        return d


class DataGrid:
    def __init__(self, columns: list[Col], load: Callable[[], list[dict]], *,
                 on_open: Callable[[dict], None] | None = None,
                 groupable: dict[str, str] | None = None,
                 default_group: str | None = None,
                 filename: str = 'liste',
                 row_class: str | None = None,
                 height: str = 'calc(100vh - 250px)') -> None:
        self.columns = columns
        self.load = load
        self.on_open = on_open
        self.groupable = groupable or {}
        self.filename = filename
        self.collapsed: set[str] = set()
        self.group_by: str | None = default_group
        self.search_text = ''
        self.rows: list[dict] = []

        with ui.row().classes('w-full items-center gap-2'):
            ui.input(placeholder='Listede ara…', on_change=lambda e: self._search(e.value)) \
                .props('outlined dense clearable').classes('w-72').props('prepend-icon=search')
            if self.groupable:
                ui.select({None: 'Gruplama yok', **self.groupable}, value=self.group_by, label='Grupla',
                          on_change=lambda e: self._set_group(e.value)).props('outlined dense').classes('w-52')
            ui.space()
            self.info = ui.label().classes('text-sm text-grey')
            ui.button('Excel', icon='download', on_click=self.export).props('flat dense')

        row_class_fn = ('p => p.data && p.data._grup ? "vt-group-row" : '
                        + (f'({row_class})(p)' if row_class else '""'))
        self.grid = ui.aggrid({
            'columnDefs': [c.coldef() for c in columns],
            'rowData': [],
            'defaultColDef': {'sortable': True, 'filter': True, 'resizable': True},
            'localeText': LOCALE_TR,
            'animateRows': False,
            'suppressCellFocus': True,
            ':getRowClass': row_class_fn,
            'rowHeight': 36,
        }, auto_size_columns=False).classes('w-full').style(f'height: {height}')
        self.grid.on('cellClicked', self._clicked)
        ui.add_css('.vt-group-row { font-weight: 600; background: color-mix(in srgb, var(--vt-accent) 18%, transparent) !important; cursor: pointer; }'
                   '.vt-row-warn { background: rgba(239,108,0,.10) !important; }'
                   '.vt-row-muted { opacity: .55; }')
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self) -> None:
        self.rows = self.load()
        self._render()

    def _visible_rows(self) -> list[dict]:
        text = self.search_text.casefold().strip()
        if not text:
            return self.rows
        return [r for r in self.rows
                if any(text in str(r.get(c.field, '')).casefold() for c in self.columns)]

    def _render(self) -> None:
        rows = self._visible_rows()
        totals = [c for c in self.columns if c.total]
        out: list[dict] = []
        if self.group_by:
            groups: dict[str, list[dict]] = {}
            for r in rows:
                groups.setdefault(str(r.get(self.group_by) or '—'), []).append(r)
            first = self.columns[0].field
            for key in sorted(groups, key=str.casefold):
                items = groups[key]
                open_ = key not in self.collapsed
                header = {'_grup': key, first: f'{"▾" if open_ else "▸"} {key} ({len(items)})'}
                for c in totals:
                    header[c.field] = round(sum(float(i.get(c.field) or 0) for i in items), 2)
                out.append(header)
                if open_:
                    out.extend(items)
        else:
            out = rows
        self.grid.options['rowData'] = out
        self.grid.update()
        summary = f'{len(rows)} kayıt'
        for c in totals:
            total = sum(float(r.get(c.field) or 0) for r in rows)
            val = f'{total:,.2f}'.replace(',', '_').replace('.', ',').replace('_', '.')
            summary += f' · {c.title}: {val}' + (' ₺' if c.kind == 'money' else '')
        self.info.text = summary

    def _search(self, text: str | None) -> None:
        self.search_text = text or ''
        self._render()

    def _set_group(self, field: str | None) -> None:
        self.group_by = field
        self.collapsed.clear()
        self._render()

    def _clicked(self, e) -> None:  # noqa: ANN001
        data = e.args.get('data') or {}
        if data.get('_grup') is not None:
            key = data['_grup']
            (self.collapsed.discard if key in self.collapsed else self.collapsed.add)(key)
            self._render()
        elif self.on_open:
            self.on_open(data)

    def export(self) -> None:
        cols = [(c.field, c.title) for c in self.columns if not c.hide]
        data = to_xlsx(cols, self._visible_rows())
        ui.download.content(data, f'{self.filename}_{datetime.now():%Y%m%d}.xlsx')
