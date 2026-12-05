"""Sistem sayfaları: kullanıcılar, roller, tanımlar, ayarlar, denetim günlüğü, yedekleme."""
from __future__ import annotations

import json

from nicegui import events, ui
from sqlmodel import select

from .. import audit, auth, backup, files, registry, settings, users
from ..db import session
from ..formatting import boyut, tarih_saat
from ..models import Definition
from ..permissions import CurrentUser, all_permissions
from ..seed import DEFINITION_KINDS
from ..ui.layout import page_header, secure_page
from .dashboard import ACTION_LABELS


def _err(fn):  # noqa: ANN001, ANN202
    """İş kuralı hatalarını kullanıcıya bildirim olarak gösterir."""
    def run(*a, **kw):  # noqa: ANN002, ANN003, ANN202
        try:
            return fn(*a, **kw)
        except ValueError as exc:
            ui.notify(str(exc), type='negative')
            return None
    return run


# ---------------------------------------------------------------- Kullanıcılar
def _users_page(user: CurrentUser) -> None:
    header = page_header('Kullanıcılar', 'Sisteme giriş yapabilen kişiler ve rolleri')

    @ui.refreshable
    def table() -> None:
        rows = [{'id': u.id, 'username': u.username, 'full_name': u.full_name, 'role': r.name, 'role_id': r.id,
                 'active': 'Aktif' if u.active else 'Pasif', 'active_b': u.active,
                 'last_login': tarih_saat(u.last_login) or '—'} for u, r in users.list_users()]
        t = ui.table(columns=[
            {'name': 'username', 'label': 'Kullanıcı adı', 'field': 'username', 'align': 'left', 'sortable': True},
            {'name': 'full_name', 'label': 'Ad soyad', 'field': 'full_name', 'align': 'left', 'sortable': True},
            {'name': 'role', 'label': 'Rol', 'field': 'role', 'align': 'left', 'sortable': True},
            {'name': 'active', 'label': 'Durum', 'field': 'active', 'align': 'left'},
            {'name': 'last_login', 'label': 'Son giriş', 'field': 'last_login', 'align': 'left'},
        ], rows=rows, row_key='id').props('flat bordered').classes('w-full')
        t.on('row-click', lambda e: edit_dialog(e.args[1]))

    def edit_dialog(row: dict | None) -> None:
        roles = {r.id: r.name for r in users.list_roles()}
        with ui.dialog() as dlg, ui.card().classes('w-[440px] gap-3'):
            ui.label('Kullanıcıyı düzenle' if row else 'Yeni kullanıcı').classes('text-lg font-bold')
            username = ui.input('Kullanıcı adı', value=row['username'] if row else '').props('outlined') \
                .classes('w-full')
            if row:
                username.disable()
            full_name = ui.input('Ad soyad', value=row['full_name'] if row else '').props('outlined').classes('w-full')
            role = ui.select(roles, label='Rol', value=row['role_id'] if row else None).props('outlined') \
                .classes('w-full')
            active = ui.switch('Aktif', value=row['active_b'] if row else True)
            pw = ui.input('Yeni parola' if row else 'Parola', password=True, password_toggle_button=True) \
                .props('outlined').classes('w-full')
            if row:
                ui.label('Parolayı değiştirmek istemiyorsanız boş bırakın.').classes('text-xs text-grey -mt-2')

            @_err
            def save() -> None:
                if not role.value:
                    raise ValueError('Rol seçin.')
                if row:
                    users.update_user(row['id'], full_name=full_name.value or '', role_id=role.value,
                                      active=active.value, by=user)
                    if pw.value:
                        auth.change_password(row['id'], pw.value, by=user)
                else:
                    new = auth.create_user(username.value or '', full_name.value or '', pw.value or '',
                                           role.value, by=user)
                    if not active.value:
                        users.update_user(new.id, full_name=new.full_name, role_id=role.value, active=False, by=user)
                dlg.close()
                ui.notify('Kaydedildi.', type='positive')
                table.refresh()

            with ui.row().classes('w-full justify-end'):
                ui.button('Vazgeç', on_click=dlg.close).props('flat')
                ui.button('Kaydet', on_click=save).props('unelevated')
        dlg.open()

    with header:
        ui.button('Yeni kullanıcı', icon='person_add', on_click=lambda: edit_dialog(None)).props('unelevated')
    table()
    ui.label('Düzenlemek için satıra tıklayın.').classes('text-xs text-grey')


# ---------------------------------------------------------------- Roller
def _roles_page(user: CurrentUser) -> None:
    header = page_header('Roller ve yetkiler', 'Her rolün hangi modülde ne yapabileceği')
    state: dict = {'role_id': None}
    perms_by_module: dict[str, list[tuple[str, str]]] = {}
    modules_by_id = {}
    for m, key, label in all_permissions():
        perms_by_module.setdefault(m.id, []).append((key, label))
        modules_by_id[m.id] = m

    @ui.refreshable
    def body() -> None:
        roles = users.list_roles()
        if state['role_id'] is None and roles:
            state['role_id'] = roles[0].id
        current = next((r for r in roles if r.id == state['role_id']), None)
        with ui.row().classes('w-full gap-4 items-start no-wrap'):
            with ui.card().classes('w-[230px] shrink-0 p-0'):
                with ui.list().classes('w-full'):
                    for r in roles:
                        with ui.item(on_click=lambda r=r: (state.update(role_id=r.id), body.refresh())) \
                                .classes('vt-menu-active' if r.id == state['role_id'] else ''):
                            with ui.item_section():
                                ui.item_label(r.name)
                                ui.item_label(r.description).props('caption')
            if current is None:
                return
            with ui.card().classes('flex-1 min-w-0 overflow-x-auto'):
                name = ui.input('Rol adı', value=current.name).props('outlined dense').classes('w-full')
                desc = ui.input('Açıklama', value=current.description).props('outlined dense').classes('w-full')
                checks: dict[str, ui.checkbox] = {}
                if current.is_system:
                    ui.label('Yönetici rolü tüm yetkilere sahiptir ve değiştirilemez.').classes('text-grey my-2')
                else:
                    granted = set(current.perm_list())
                    with ui.grid(columns='minmax(180px,1fr) repeat(5, minmax(90px, auto))') \
                            .classes('w-full items-center gap-x-2 gap-y-0 mt-2'):
                        ui.label('Modül').classes('font-semibold')
                        actions = list(registry.STANDARD_ACTIONS.items())
                        for _a, label in actions:
                            ui.label(label).classes('font-semibold text-center')
                        for mid, items in perms_by_module.items():
                            m = modules_by_id[mid]
                            item_map = dict(items)
                            if not any(m.perm(a) in item_map for a, _ in actions):
                                continue  # yalnız özel yetkisi olan modül (ör. Sistem) aşağıda listelenir
                            ui.label(f'{m.name}' + (' (yakında)' if m.is_placeholder else '')) \
                                .classes('py-1 border-t')
                            for a, _label in actions:
                                key = m.perm(a)
                                cell = ui.element('div').classes('flex justify-center border-t')
                                with cell:
                                    if key in item_map:
                                        checks[key] = ui.checkbox(value=key in granted).props('dense')
                        extra = [(m, k, lbl) for m, k, lbl in all_permissions()
                                 if k.split('.', 1)[1] not in registry.STANDARD_ACTIONS]
                    if extra:
                        ui.label('Özel yetkiler').classes('font-semibold mt-4')
                        for m, key, label in extra:
                            checks[key] = ui.checkbox(f'{m.name}: {label}', value=key in granted).props('dense')

                @_err
                def save() -> None:
                    perms = [k for k, c in checks.items() if c.value]
                    users.save_role(current.id, name=name.value or '', description=desc.value or '',
                                    perms=perms, by=user)
                    ui.notify('Rol kaydedildi.', type='positive')
                    body.refresh()

                @_err
                def remove() -> None:
                    users.delete_role(current.id, by=user)
                    state['role_id'] = None
                    ui.notify('Rol silindi.', type='positive')
                    body.refresh()

                with ui.row().classes('w-full justify-end mt-3'):
                    if not current.is_system:
                        ui.button('Sil', icon='delete', on_click=remove).props('flat color=negative')
                    ui.button('Kaydet', icon='save', on_click=save).props('unelevated')

    @_err
    def new_role() -> None:
        role = users.save_role(None, name=f'Yeni rol {len(users.list_roles()) + 1}', description='', perms=[], by=user)
        state['role_id'] = role.id
        body.refresh()

    with header:
        ui.button('Yeni rol', icon='add', on_click=new_role).props('unelevated')
    body()


# ---------------------------------------------------------------- Tanımlar
def _definitions_page(user: CurrentUser) -> None:
    page_header('Ortak tanımlar', 'Tüm modüllerde kullanılan birim, KDV oranı ve etiketler')
    with ui.tabs().classes('w-full') as tabs:
        tab_objs = {k: ui.tab(k, label=v) for k, v in DEFINITION_KINDS.items()}
    with ui.tab_panels(tabs, value=next(iter(tab_objs.values()))).classes('w-full'):
        for kind, tab in tab_objs.items():
            with ui.tab_panel(tab):
                _definition_editor(kind, user)


def _definition_editor(kind: str, user: CurrentUser) -> None:
    has_value = kind == 'kdv'

    @ui.refreshable
    def listing() -> None:
        with session() as s:
            items = list(s.exec(select(Definition).where(Definition.kind == kind).order_by(Definition.sort)))
        with ui.column().classes('w-full max-w-[560px] gap-1'):
            for d in items:
                with ui.row().classes('w-full items-center gap-2 no-wrap'):
                    name = ui.input(value=d.name).props('dense outlined').classes('flex-1')
                    value = ui.number(value=d.value, format='%.0f').props('dense outlined suffix=%') \
                        .classes('w-28') if has_value else None
                    active = ui.switch(value=d.active).tooltip('Aktif')

                    def save(d=d, name=name, value=value, active=active) -> None:  # noqa: ANN001
                        with session() as s:
                            obj = s.get(Definition, d.id)
                            obj.name = (name.value or '').strip() or obj.name
                            obj.value = value.value if value else obj.value
                            obj.active = active.value
                            changes = audit.diff(obj)
                            s.add(obj)
                            s.commit()
                        if changes:
                            audit.log('duzenle', user=user, entity='tanim', entity_id=d.id,
                                      summary=f'Tanım güncellendi: {obj.name}', changes=changes)
                            ui.notify('Kaydedildi.', type='positive')

                    ui.button(icon='save', on_click=save).props('flat round dense')

    def add() -> None:
        with session() as s:
            count = len(s.exec(select(Definition).where(Definition.kind == kind)).all())
            d = Definition(kind=kind, name='Yeni', value=0 if has_value else None, sort=count)
            s.add(d)
            s.commit()
            s.refresh(d)
        audit.log('ekle', user=user, entity='tanim', entity_id=d.id, summary=f'Tanım eklendi ({kind})')
        listing.refresh()

    listing()
    ui.button('Ekle', icon='add', on_click=add).props('flat')


# ---------------------------------------------------------------- Ayarlar
def _settings_page(user: CurrentUser) -> None:
    page_header('Ayarlar', 'Firma kimliği, sistem ve modüller')
    with ui.tabs() as tabs:
        t_firma = ui.tab('Firma')
        t_sistem = ui.tab('Sistem')
        t_mod = ui.tab('Modüller')
    with ui.tab_panels(tabs, value=t_firma).classes('w-full'):
        with ui.tab_panel(t_firma):
            _firma_settings(user)
        with ui.tab_panel(t_sistem):
            _system_settings(user)
        with ui.tab_panel(t_mod):
            _module_settings(user)


def _firma_settings(user: CurrentUser) -> None:
    fields = [
        ('firma.unvan', 'Firma unvanı'), ('firma.kisa_ad', 'Kısa ad (logo yoksa üst barda görünür)'),
        ('firma.adres', 'Adres (tekliflerin sağ şeridinde)'), ('firma.telefon', 'Telefon'),
        ('firma.eposta', 'E-posta'), ('firma.vergi_dairesi', 'Vergi dairesi'), ('firma.vergi_no', 'Vergi no'),
        ('teklif.sayfa_basligi', 'Teklif sayfa başlığı'),
    ]
    with ui.row().classes('w-full gap-6 items-start'):
        with ui.card().classes('flex-1 min-w-[360px] gap-2'):
            inputs = {k: ui.input(label, value=settings.get(k) or '').props('outlined dense').classes('w-full')
                      for k, label in fields}
            color = ui.color_input('Vurgu rengi', value=settings.get('firma.renk')).props('outlined dense')

            def save() -> None:
                for key, inp in inputs.items():
                    settings.set(key, (inp.value or '').strip(), user)
                settings.set('firma.renk', color.value or '#F5C400', user)
                ui.notify('Firma bilgileri kaydedildi. Renk değişikliği sayfa yenilenince uygulanır.',
                          type='positive')

            ui.button('Kaydet', icon='save', on_click=save).props('unelevated')

        with ui.card().classes('w-[320px] gap-2 items-center'):
            ui.label('Logo').classes('vt-card-title self-start')

            @ui.refreshable
            def preview() -> None:
                if settings.get('firma.logo'):
                    ui.image(f'/firma/logo?t={ui.context.client.id}').classes('w-56').props('fit=contain')
                else:
                    ui.label('Logo yüklenmedi').classes('text-grey')

            preview()

            async def on_upload(e: events.UploadEventArguments) -> None:
                data = await e.file.read()
                rel, _ = files.save_bytes(data, e.file.name, 'firma')
                settings.set('firma.logo', rel, user)
                preview.refresh()
                ui.notify('Logo güncellendi.', type='positive')

            ui.upload(label='PNG / JPG / SVG seçin', on_upload=on_upload, auto_upload=True,
                      max_file_size=5_000_000).props('accept="image/*" flat bordered').classes('w-full')

            def remove() -> None:
                settings.set('firma.logo', '', user)
                preview.refresh()

            ui.button('Logoyu kaldır', on_click=remove).props('flat dense color=negative')


def _system_settings(user: CurrentUser) -> None:
    with ui.card().classes('w-[480px] gap-3'):
        hours = ui.number('Oturum süresi (saat)', value=settings.get('sistem.oturum_suresi_saat'),
                          min=1, max=72, step=1).props('outlined dense')
        keep = ui.number('Saklanacak yedek sayısı', value=settings.get('sistem.yedek_sayisi'),
                         min=1, max=365, step=1).props('outlined dense')
        auto = ui.switch('Günlük otomatik yedek', value=settings.get('sistem.otomatik_yedek'))

        def save() -> None:
            settings.set('sistem.oturum_suresi_saat', int(hours.value or 10), user)
            settings.set('sistem.yedek_sayisi', int(keep.value or 14), user)
            settings.set('sistem.otomatik_yedek', bool(auto.value), user)
            ui.notify('Kaydedildi.', type='positive')

        ui.button('Kaydet', icon='save', on_click=save).props('unelevated')


def _module_settings(user: CurrentUser) -> None:
    ui.label('Kapattığınız modüller menüden kalkar; verileri silinmez.').classes('text-grey mb-2')
    disabled = set(settings.get('sistem.kapali_moduller') or [])
    with ui.card().classes('w-full max-w-[760px] p-0'):
        with ui.list().props('separator').classes('w-full'):
            for m in registry.modules():
                with ui.item():
                    with ui.item_section().props('avatar'):
                        ui.icon(m.icon)
                    with ui.item_section():
                        ui.item_label(m.name)
                        caption = m.group + (f' · {m.planned_phase}. aşamada gelecek' if m.is_placeholder else '')
                        ui.item_label(caption).props('caption')
                    with ui.item_section().props('side'):
                        if m.core:
                            ui.label('Çekirdek').classes('text-xs text-grey')
                        else:
                            def toggle(e: events.ValueChangeEventArguments, mid: str = m.id) -> None:
                                current = set(settings.get('sistem.kapali_moduller') or [])
                                (current.discard if e.value else current.add)(mid)
                                settings.set('sistem.kapali_moduller', sorted(current), user)
                                ui.notify('Menü sayfa yenilenince güncellenir.')
                            ui.switch(value=m.id not in disabled, on_change=toggle)


# ---------------------------------------------------------------- Denetim günlüğü
def _audit_page(user: CurrentUser) -> None:
    page_header('Denetim günlüğü', 'Sistemde yapılan tüm işlemler')
    with ui.row().classes('items-center gap-2'):
        text = ui.input('Ara (açıklama / kullanıcı)').props('outlined dense clearable').classes('w-72')
        action = ui.select({None: 'Tümü', **ACTION_LABELS}, value=None, label='İşlem') \
            .props('outlined dense').classes('w-44')

    @ui.refreshable
    def table() -> None:
        rows = []
        for a in audit.recent(500, action=action.value, text=(text.value or None)):
            changes = ''
            if a.changes:
                changes = '; '.join(f'{k}: {v[0]} → {v[1]}' for k, v in json.loads(a.changes).items())
            rows.append({'id': a.id, 'at': tarih_saat(a.at), 'user': a.username or '—',
                         'action': ACTION_LABELS.get(a.action, a.action), 'entity': a.entity,
                         'summary': a.summary, 'changes': changes})
        ui.table(columns=[
            {'name': 'at', 'label': 'Zaman', 'field': 'at', 'align': 'left'},
            {'name': 'user', 'label': 'Kullanıcı', 'field': 'user', 'align': 'left'},
            {'name': 'action', 'label': 'İşlem', 'field': 'action', 'align': 'left'},
            {'name': 'entity', 'label': 'Kayıt türü', 'field': 'entity', 'align': 'left'},
            {'name': 'summary', 'label': 'Açıklama', 'field': 'summary', 'align': 'left'},
            {'name': 'changes', 'label': 'Değişiklik', 'field': 'changes', 'align': 'left',
             'style': 'max-width: 420px; white-space: normal'},
        ], rows=rows, row_key='id', pagination=25).props('flat bordered dense').classes('w-full')

    text.on_value_change(table.refresh)
    action.on_value_change(table.refresh)
    table()


# ---------------------------------------------------------------- Yedekleme
def _backup_page(user: CurrentUser) -> None:
    header = page_header('Yedekleme', 'Veritabanı ve yüklenen dosyalar tek zip dosyasında saklanır')

    @ui.refreshable
    def listing() -> None:
        items = backup.list_backups()
        if not items:
            ui.label('Henüz yedek yok.').classes('text-grey')
            return
        with ui.card().classes('w-full max-w-[900px] p-0'):
            with ui.list().props('separator').classes('w-full'):
                for b in items:
                    with ui.item():
                        with ui.item_section().props('avatar'):
                            ui.icon('inventory_2')
                        with ui.item_section():
                            ui.item_label(tarih_saat(b.created))
                            ui.item_label(f'{b.reason} · {boyut(b.size)} · {b.path.name}').props('caption')
                        with ui.item_section().props('side'):
                            with ui.row().classes('gap-1'):
                                ui.button(icon='download', on_click=lambda b=b: ui.download.file(b.path)) \
                                    .props('flat round dense').tooltip('İndir')
                                ui.button(icon='settings_backup_restore', on_click=lambda b=b: confirm_restore(b)) \
                                    .props('flat round dense color=negative').tooltip('Geri yükle')

    def make() -> None:
        path = backup.create_backup('elle', user=user)
        ui.notify(f'Yedek alındı: {path.name}', type='positive')
        listing.refresh()

    def confirm_restore(b: backup.BackupInfo) -> None:
        with ui.dialog() as dlg, ui.card().classes('w-[460px]'):
            ui.label('Yedeği geri yükle').classes('text-lg font-bold')
            ui.label(f'{tarih_saat(b.created)} tarihli yedek geri yüklenecek. Bu tarihten sonra yapılan '
                     'tüm değişiklikler kaybolur. Geri yüklemeden önce mevcut durumun yedeği otomatik alınır.')
            ui.label('İşlemden sonra uygulamayı kapatıp yeniden başlatın.').classes('font-semibold')

            def go() -> None:
                try:
                    backup.restore(b.path, user=user)
                except ValueError as exc:
                    ui.notify(str(exc), type='negative')
                    return
                dlg.close()
                ui.notify('Yedek geri yüklendi. Uygulamayı yeniden başlatın.', type='warning', timeout=0,
                          close_button='Tamam')
                listing.refresh()

            with ui.row().classes('w-full justify-end'):
                ui.button('Vazgeç', on_click=dlg.close).props('flat')
                ui.button('Geri yükle', on_click=go).props('unelevated color=negative')
        dlg.open()

    with header:
        ui.button('Şimdi yedek al', icon='backup', on_click=make).props('unelevated')
    keep = settings.get('sistem.yedek_sayisi')
    auto = 'açık' if settings.get('sistem.otomatik_yedek') else 'kapalı'
    ui.label(f'Günlük otomatik yedek {auto}; son {keep} yedek saklanır. Yedekleri düzenli olarak '
             'harici diske veya buluta kopyalamanız önerilir.').classes('text-grey mb-2')
    listing()


# ---------------------------------------------------------------- Kayıt
SYSTEM_PAGES = [
    ('/sistem/kullanicilar', 'Kullanıcılar', 'group', 'kullanicilar', _users_page),
    ('/sistem/roller', 'Roller ve yetkiler', 'admin_panel_settings', 'kullanicilar', _roles_page),
    ('/sistem/tanimlar', 'Ortak tanımlar', 'list_alt', 'ayarlar', _definitions_page),
    ('/sistem/ayarlar', 'Ayarlar', 'tune', 'ayarlar', _settings_page),
    ('/sistem/denetim', 'Denetim günlüğü', 'history', 'denetim', _audit_page),
    ('/sistem/yedekleme', 'Yedekleme', 'backup', 'yedek', _backup_page),
]


def register() -> None:
    for path, title, _icon, action, fn in SYSTEM_PAGES:
        secure_page(path, title, permission=f'sistem.{action}')(fn)
