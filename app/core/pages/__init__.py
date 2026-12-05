"""Çekirdek sayfalarını ve çekirdek modüllerini (Ana Pano, Sistem) kaydeder."""
from __future__ import annotations

from nicegui import ui

from .. import backup, registry
from ..permissions import CurrentUser
from ..ui.layout import secure_page
from . import dashboard, public, system


def _system_notifications(user: CurrentUser) -> list[registry.Notice]:
    if not user.can('sistem.yedek'):
        return []
    age = backup.last_backup_age_hours()
    if age is None or age > 48:
        return [registry.Notice('Son 2 günde yedek alınmamış.', '/sistem/yedekleme', 'warning')]
    return []


CORE_MODULES = [
    registry.Module(
        id='pano', name='Ana Pano', icon='dashboard', group='Genel', order=0, core=True,
        actions={'goruntule': 'Görüntüle'},
        menu=[registry.MenuItem('Ana Pano', '/', 'dashboard')],
        register_pages=dashboard.register,
    ),
    registry.Module(
        id='sistem', name='Sistem', icon='settings', group='Sistem', order=0, core=True,
        actions={'kullanicilar': 'Kullanıcı ve rol yönetimi', 'ayarlar': 'Ayarlar ve tanımlar',
                 'denetim': 'Denetim günlüğü', 'yedek': 'Yedekleme'},
        menu=[registry.MenuItem(title, path, icon, f'sistem.{action}')
              for path, title, icon, action, _fn in system.SYSTEM_PAGES],
        register_pages=system.register,
        notifications=_system_notifications,
    ),
]


def _placeholder(module: registry.Module) -> None:
    @secure_page(module.home, module.name, permission=module.perm(), module_id=module.id)
    def page(user: CurrentUser) -> None:
        with ui.column().classes('w-full max-w-[760px] mx-auto mt-10 gap-3'):
            with ui.row().classes('items-center gap-3'):
                ui.icon(module.icon, size='48px').classes('text-grey-7')
                with ui.column().classes('gap-0'):
                    ui.label(module.name).classes('text-2xl font-bold')
                    ui.label(f'{module.group} · {module.planned_phase}. aşamada geliştirilecek').classes('text-grey')
            if module.description:
                ui.label(module.description)
            if module.features:
                with ui.card().classes('w-full'):
                    ui.label('Planlanan özellikler').classes('vt-card-title')
                    for f in module.features:
                        with ui.row().classes('items-start gap-2 no-wrap'):
                            ui.icon('check_circle_outline', size='18px').classes('text-grey mt-[2px]')
                            ui.label(f)


def register_core() -> None:
    for m in CORE_MODULES:
        registry.register(m)


def register_pages() -> None:
    public.register()
    registry.register_all_pages()
    for m in registry.modules():
        if m.is_placeholder and m.register_pages is None:
            _placeholder(m)
