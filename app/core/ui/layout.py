"""Ortak sayfa çerçevesi: üst bar, gruplanmış sol menü, arama, bildirimler, yetki kontrolü."""
from __future__ import annotations

import functools
import inspect
from collections.abc import Callable

from nicegui import app, ui

from .. import auth, config, registry, settings
from ..permissions import CurrentUser

DARK = '#111111'


def apply_theme() -> None:
    accent = settings.get('firma.renk') or '#F5C400'
    ui.colors(primary=DARK, secondary=accent, accent=accent, positive='#2e7d32',
              negative='#c62828', warning='#ef6c00', info='#0277bd')
    ui.add_css(f'''
      :root {{ --vt-accent: {accent}; }}
      .vt-accent-bar {{ border-bottom: 3px solid var(--vt-accent); }}
      .vt-menu-active {{ background: color-mix(in srgb, var(--vt-accent) 22%, transparent);
                         border-left: 4px solid var(--vt-accent); font-weight: 600; }}
      .vt-card-title {{ font-size: .8rem; letter-spacing: .06em; text-transform: uppercase; opacity: .7; }}
      .vt-kpi {{ font-size: 1.8rem; font-weight: 700; }}
      .nicegui-content {{ padding: 1.25rem 1.5rem; }}
      body.body--light {{ background: #f4f5f7; color: #1d1d1d; }}
      body.body--dark {{ background: #121212; }}
    ''')
    app.storage.user.setdefault('dark', False)
    ui.dark_mode().bind_value(app.storage.user, 'dark')


def _logo(height: str = '34px') -> None:
    logo = settings.get('firma.logo')
    if logo:
        ui.image('/firma/logo').style(f'height:{height}; width:auto').props('fit=contain no-spinner')
    else:
        with ui.element('div').classes('px-2 rounded font-black tracking-wider text-black') \
                .style('background: var(--vt-accent); font-size: 1.05rem'):
            ui.label(settings.get('firma.kisa_ad') or 'PROF')


def _search_dialog(user: CurrentUser) -> ui.dialog:
    with ui.dialog() as dialog, ui.card().classes('w-[640px] max-w-full'):
        box = ui.input(placeholder='Müşteri, malzeme, teklif no, sayfa…').props('autofocus outlined dense clearable') \
            .classes('w-full')
        results = ui.column().classes('w-full gap-0')

        def run() -> None:
            results.clear()
            text = (box.value or '').strip()
            if len(text) < 2:
                return
            found: list[registry.SearchResult] = []
            lower = text.casefold()
            for m in registry.enabled_modules():
                for item in m.menu:
                    if user.can(item.permission or m.perm()) and lower in item.label.casefold():
                        found.append(registry.SearchResult(item.label, f'Sayfa · {m.group}', item.path, item.icon))
                if m.search and user.can(m.perm()):
                    found.extend(m.search(text, user))
            with results:
                if not found:
                    ui.label('Sonuç bulunamadı.').classes('text-grey p-2')
                for r in found[:30]:
                    with ui.item(on_click=lambda r=r: (dialog.close(), ui.navigate.to(r.path))):
                        with ui.item_section().props('avatar'):
                            ui.icon(r.icon)
                        with ui.item_section():
                            ui.item_label(r.title)
                            ui.item_label(r.subtitle).props('caption')

        box.on_value_change(run)
    return dialog


def _notifications(user: CurrentUser) -> list[registry.Notice]:
    notes: list[registry.Notice] = []
    for m in registry.enabled_modules():
        if m.notifications and user.can(m.perm()):
            try:
                notes.extend(m.notifications(user))
            except Exception as exc:  # noqa: BLE001 — bir modül hatası tüm sayfayı düşürmesin
                notes.append(registry.Notice(f'{m.name}: bildirim alınamadı ({exc})', level='negative'))
    return notes


def frame(user: CurrentUser, title: str, active_path: str) -> None:
    apply_theme()
    search = _search_dialog(user)

    with ui.header(elevated=False).classes('items-center gap-2 px-3 py-2 vt-accent-bar') \
            .style(f'background:{DARK}'):
        ui.button(icon='menu', on_click=lambda: drawer.toggle()).props('flat round color=white')
        with ui.link(target='/').classes('no-underline flex items-center gap-2'):
            _logo()
        ui.label(title).classes('text-white text-lg font-medium ml-2 truncate')
        ui.space()
        ui.button(icon='search', on_click=search.open).props('flat round color=white').tooltip('Ara')
        notes = _notifications(user)
        with ui.button(icon='notifications').props('flat round color=white'):
            if notes:
                ui.badge(str(len(notes)), color='negative').props('floating')
            with ui.menu().classes('min-w-[320px]'):
                if not notes:
                    ui.label('Bildirim yok').classes('p-3 text-grey')
                for n in notes:
                    icon = {'negative': 'error', 'warning': 'warning'}.get(n.level, 'info')
                    with ui.menu_item(on_click=lambda n=n: ui.navigate.to(n.path)).classes('gap-2'):
                        ui.icon(icon, color=n.level)
                        ui.label(n.text)
        dark = ui.button(on_click=lambda: app.storage.user.update(dark=not app.storage.user.get('dark'))) \
            .props('flat round color=white')
        dark.bind_icon_from(app.storage.user, 'dark', lambda d: 'light_mode' if d else 'dark_mode')
        with ui.button(icon='account_circle').props('flat round color=white'):
            with ui.menu():
                with ui.column().classes('px-4 py-2 gap-0'):
                    ui.label(user.display).classes('font-semibold')
                    ui.label(user.role_name).classes('text-xs text-grey')
                ui.separator()
                ui.menu_item('Parolamı değiştir', on_click=lambda: ui.navigate.to('/profil'))
                ui.menu_item('Çıkış', on_click=lambda: ui.navigate.to('/cikis'))

    with ui.left_drawer(value=True, bordered=True).classes('p-0').props('width=250') as drawer:
        visible = [m for m in registry.enabled_modules()
                   if any(user.can(i.permission or m.perm()) for i in m.menu)]
        # Etkin menü öğesi: yolu sayfa yoluna eşit olan ya da en uzun ön ek olan öğe
        candidates = [i.path for m in visible for i in m.menu
                      if i.path == active_path or (i.path != '/' and active_path.startswith(i.path + '/'))]
        active_item = max(candidates, key=len) if candidates else None
        for group, group_icon in registry.GROUPS:
            group_modules = [m for m in visible if m.group == group]
            if not group_modules:
                continue
            with ui.expansion(group, icon=group_icon, value=True).classes('w-full') \
                    .props('dense header-class="text-xs uppercase tracking-wider font-semibold opacity-70"'):
                with ui.list().props('dense').classes('w-full'):
                    for m in group_modules:
                        for item in m.menu:
                            if not user.can(item.permission or m.perm()):
                                continue
                            active = item.path == active_item
                            with ui.item(on_click=lambda p=item.path: ui.navigate.to(p)) \
                                    .classes('pl-6' + (' vt-menu-active' if active else '')):
                                with ui.item_section().props('avatar').classes('min-w-0 pr-2'):
                                    ui.icon(item.icon, size='20px')
                                with ui.item_section():
                                    label = item.label + (' ·  yakında' if m.is_placeholder else '')
                                    ui.item_label(label).classes('text-grey' if m.is_placeholder else '')
        ui.label(f'{config.APP_NAME} v{config.APP_VERSION}').classes('text-xs text-grey p-4')


def page_header(title: str, subtitle: str = '') -> ui.row:
    """Sayfa başlığı satırı; sağ tarafına buton eklemek için döndürülen satır kullanılabilir."""
    with ui.row().classes('w-full items-end justify-between mb-2') as row:
        with ui.column().classes('gap-0'):
            ui.label(title).classes('text-2xl font-bold')
            if subtitle:
                ui.label(subtitle).classes('text-grey')
    return row


def secure_page(path: str, title: str, permission: str | None = None,
                module_id: str | None = None) -> Callable:
    """Giriş + yetki + modül açık mı kontrolü yapan sayfa dekoratörü.

    Sarılan fonksiyonun ilk parametresi oturumdaki kullanıcıdır (CurrentUser);
    diğer parametreleri NiceGUI'ye yol parametresi olarak iletilir.
    """
    def decorator(func: Callable) -> Callable:
        sig = inspect.signature(func)
        params = list(sig.parameters.values())[1:]

        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            if auth.needs_setup():
                ui.navigate.to('/kurulum')
                return
            user = auth.current_user()
            if user is None:
                app.storage.user['sonraki'] = path if '{' not in path else '/'
                ui.navigate.to('/giris')
                return
            frame(user, title, path)
            if module_id and not registry.is_enabled(module_id):
                _message('extension_off', 'Bu modül kapalı',
                         'Yönetici, Ayarlar → Modüller bölümünden açabilir.')
                return
            if not user.can(permission):
                _message('lock', 'Bu sayfayı görme yetkiniz yok', 'Yöneticinizden yetki isteyin.')
                return
            result = func(user, *args, **kwargs)
            if inspect.isawaitable(result):
                await result

        wrapper.__signature__ = sig.replace(parameters=params)
        del wrapper.__wrapped__  # NiceGUI imzayı __signature__ üzerinden okusun
        ui.page(path, title=f'{title} · {config.APP_NAME}')(wrapper)
        return func
    return decorator


def _message(icon: str, title: str, text: str) -> None:
    with ui.column().classes('w-full items-center mt-24 gap-2'):
        ui.icon(icon, size='64px').classes('text-grey')
        ui.label(title).classes('text-xl font-semibold')
        ui.label(text).classes('text-grey')
