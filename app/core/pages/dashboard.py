"""Ana pano: modüllerin pano kartları + sistem özeti."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta

from nicegui import ui
from sqlmodel import col, func, select

from .. import audit, backup, config, registry
from ..db import session
from ..formatting import boyut, tarih_saat
from ..models import AuditLog, User
from ..permissions import CurrentUser
from ..ui.layout import page_header, secure_page

ACTION_LABELS = {
    'ekle': 'Ekleme', 'duzenle': 'Düzenleme', 'sil': 'Silme', 'giris': 'Giriş', 'cikis': 'Çıkış',
    'hatali_giris': 'Hatalı giriş', 'yedek': 'Yedek', 'geri_yukle': 'Geri yükleme',
}


def kpi(title: str, value: str, icon: str, hint: str = '', on_click=None) -> None:  # noqa: ANN001
    with ui.card().classes('min-w-[210px] flex-1 cursor-pointer' if on_click else 'min-w-[210px] flex-1') \
            .on('click', on_click or (lambda: None)):
        with ui.row().classes('w-full items-start justify-between no-wrap'):
            with ui.column().classes('gap-0'):
                ui.label(title).classes('vt-card-title')
                ui.label(value).classes('vt-kpi')
                if hint:
                    ui.label(hint).classes('text-xs text-grey')
            ui.icon(icon, size='28px').classes('text-grey-6')


def _activity_chart() -> None:
    start = date.today() - timedelta(days=13)
    with session() as s:
        rows = s.exec(select(AuditLog.at).where(col(AuditLog.at) >= datetime.combine(start, datetime.min.time()))).all()
    counts = Counter(r.date() for r in rows)
    days = [start + timedelta(days=i) for i in range(14)]
    ui.echart({
        'grid': {'left': 36, 'right': 12, 'top': 16, 'bottom': 28},
        'tooltip': {'trigger': 'axis'},
        'xAxis': {'type': 'category', 'data': [d.strftime('%d.%m') for d in days],
                  'axisTick': {'show': False}},
        'yAxis': {'type': 'value', 'minInterval': 1, 'splitLine': {'lineStyle': {'opacity': .3}}},
        'series': [{'type': 'bar', 'name': 'İşlem', 'data': [counts.get(d, 0) for d in days],
                    'itemStyle': {'color': '#F5C400', 'borderRadius': [3, 3, 0, 0]}}],
    }).classes('w-full h-56')


def register() -> None:
    @secure_page('/', 'Ana Pano', permission='pano.goruntule')
    def pano(user: CurrentUser) -> None:
        page_header(f'Hoş geldiniz, {user.display}', 'Günün özeti')

        # Modüllerin kendi pano kartları
        cards = [(m, c) for m in registry.enabled_modules() if user.can(m.perm()) for c in m.dashboard_cards]
        if cards:
            with ui.row().classes('w-full gap-4'):
                for _m, card in cards:
                    card(user)

        with ui.row().classes('w-full gap-4'):
            with session() as s:
                user_count = s.exec(select(func.count()).select_from(User).where(User.active == True)).one()  # noqa: E712
            active_modules = [m for m in registry.enabled_modules() if not m.is_placeholder]
            age = backup.last_backup_age_hours()
            db_size = config.DB_PATH.stat().st_size if config.DB_PATH.exists() else 0
            kpi('Aktif kullanıcı', str(user_count), 'group')
            kpi('Çalışan modül', str(len(active_modules)), 'extension',
                f'{len([m for m in registry.modules() if m.is_placeholder])} modül geliştirme sırasında')
            kpi('Son yedek', 'Yok' if age is None else (f'{age:.0f} saat önce' if age >= 1 else 'Az önce'),
                'backup', on_click=(lambda: ui.navigate.to('/sistem/yedekleme')) if user.can('sistem.yedek') else None)
            kpi('Veritabanı', boyut(db_size), 'storage')

        with ui.row().classes('w-full gap-4 items-stretch'):
            with ui.card().classes('flex-[2] min-w-[360px]'):
                ui.label('Son 14 gün sistem hareketi').classes('vt-card-title')
                _activity_chart()
            with ui.card().classes('flex-1 min-w-[320px]'):
                ui.label('Yol haritası').classes('vt-card-title')
                planned = sorted((m for m in registry.modules() if m.is_placeholder), key=lambda m: m.planned_phase)
                for phase in sorted({m.planned_phase for m in planned}):
                    names = ', '.join(m.name for m in planned if m.planned_phase == phase)
                    with ui.row().classes('items-center gap-2 no-wrap'):
                        ui.badge(f'{phase}. aşama', color='secondary').classes('text-black')
                        ui.label(names).classes('text-sm')

        if user.can('sistem.denetim'):
            with ui.card().classes('w-full'):
                ui.label('Son aktiviteler').classes('vt-card-title')
                rows = [{'at': tarih_saat(a.at), 'user': a.username or '—',
                         'action': ACTION_LABELS.get(a.action, a.action), 'summary': a.summary}
                        for a in audit.recent(8)]
                ui.table(columns=[
                    {'name': 'at', 'label': 'Zaman', 'field': 'at', 'align': 'left'},
                    {'name': 'user', 'label': 'Kullanıcı', 'field': 'user', 'align': 'left'},
                    {'name': 'action', 'label': 'İşlem', 'field': 'action', 'align': 'left'},
                    {'name': 'summary', 'label': 'Açıklama', 'field': 'summary', 'align': 'left'},
                ], rows=rows).props('flat dense').classes('w-full')
