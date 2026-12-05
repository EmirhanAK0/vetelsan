"""Giriş, ilk kurulum, çıkış ve parola değiştirme sayfaları."""
from __future__ import annotations

from fastapi.responses import FileResponse, Response
from nicegui import app, ui

from .. import auth, config, files, settings
from ..permissions import CurrentUser
from ..ui.layout import apply_theme, page_header, secure_page


def _brand_box() -> None:
    with ui.column().classes('items-center gap-1 mb-2'):
        if settings.get('firma.logo'):
            ui.image('/firma/logo').style('height:72px; width:auto').props('fit=contain no-spinner')
        else:
            with ui.element('div').classes('px-3 py-1 rounded font-black tracking-widest text-black text-2xl') \
                    .style('background: var(--vt-accent)'):
                ui.label(settings.get('firma.kisa_ad') or 'PROF')
        ui.label(config.APP_NAME).classes('text-sm text-grey')


def register() -> None:
    @app.get('/firma/logo')
    def firma_logo():  # noqa: ANN202
        rel = settings.get('firma.logo')
        if not rel:
            return Response(status_code=404)
        try:
            path = files.absolute(rel)
        except ValueError:
            return Response(status_code=404)
        if not path.exists():
            return Response(status_code=404)
        return FileResponse(path, headers={'Cache-Control': 'no-cache'})

    @ui.page('/giris', title=f'Giriş · {config.APP_NAME}')
    def giris() -> None:
        if auth.needs_setup():
            ui.navigate.to('/kurulum')
            return
        if auth.current_user():
            ui.navigate.to('/')
            return
        apply_theme()

        def submit() -> None:
            user = auth.authenticate(username.value or '', password.value or '')
            if user is None:
                ui.notify('Kullanıcı adı veya parola hatalı.', type='negative')
                password.value = ''
                return
            auth.start_session(user)
            ui.navigate.to(app.storage.user.pop('sonraki', '/') or '/')

        with ui.card().classes('absolute-center w-[360px] p-6 gap-3'):
            _brand_box()
            username = ui.input('Kullanıcı adı').props('outlined autofocus').classes('w-full')
            password = ui.input('Parola', password=True, password_toggle_button=True) \
                .props('outlined').classes('w-full').on('keydown.enter', submit)
            ui.button('Giriş yap', on_click=submit).props('color=primary unelevated').classes('w-full')

    @ui.page('/kurulum', title=f'İlk kurulum · {config.APP_NAME}')
    def kurulum() -> None:
        if not auth.needs_setup():
            ui.navigate.to('/giris')
            return
        apply_theme()

        def submit() -> None:
            if (pw.value or '') != (pw2.value or ''):
                ui.notify('Parolalar aynı değil.', type='negative')
                return
            try:
                auth.create_first_admin(username.value or '', full_name.value or '', pw.value or '')
            except ValueError as exc:
                ui.notify(str(exc), type='negative')
                return
            user = auth.authenticate(username.value, pw.value)
            if user:
                auth.start_session(user)
            ui.notify('Kurulum tamamlandı.', type='positive')
            ui.navigate.to('/')

        with ui.card().classes('absolute-center w-[420px] p-6 gap-3'):
            _brand_box()
            ui.label('İlk kurulum').classes('text-xl font-bold')
            ui.label('Sistemi yönetecek ilk kullanıcıyı (Yönetici) oluşturun.').classes('text-grey')
            full_name = ui.input('Ad soyad').props('outlined autofocus').classes('w-full')
            username = ui.input('Kullanıcı adı', value='yonetici').props('outlined').classes('w-full')
            pw = ui.input('Parola (en az 6 karakter)', password=True, password_toggle_button=True) \
                .props('outlined').classes('w-full')
            pw2 = ui.input('Parola (tekrar)', password=True).props('outlined').classes('w-full') \
                .on('keydown.enter', submit)
            ui.button('Kurulumu tamamla', on_click=submit).props('unelevated').classes('w-full')

    @ui.page('/cikis')
    def cikis() -> None:
        auth.logout(auth.current_user())
        ui.navigate.to('/giris')

    @secure_page('/profil', 'Parolamı değiştir')
    def profil(user: CurrentUser) -> None:
        page_header('Parolamı değiştir', f'{user.display} · {user.role_name}')

        def submit() -> None:
            if new.value != new2.value:
                ui.notify('Yeni parolalar aynı değil.', type='negative')
                return
            try:
                auth.change_password(user.id, new.value or '', by=user, old_password=old.value or '')
            except ValueError as exc:
                ui.notify(str(exc), type='negative')
                return
            for field in (old, new, new2):
                field.value = ''
            ui.notify('Parola değiştirildi.', type='positive')

        with ui.card().classes('w-[420px] gap-3'):
            old = ui.input('Mevcut parola', password=True).props('outlined').classes('w-full')
            new = ui.input('Yeni parola', password=True, password_toggle_button=True).props('outlined').classes('w-full')
            new2 = ui.input('Yeni parola (tekrar)', password=True).props('outlined').classes('w-full')
            ui.button('Kaydet', on_click=submit).props('unelevated')
