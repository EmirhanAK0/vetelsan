"""Modüllerin ortak kullandığı küçük arayüz parçaları."""
from __future__ import annotations

import json
from collections.abc import Callable

from nicegui import events, ui

from .. import audit, files
from ..formatting import boyut, tarih_saat
from ..permissions import CurrentUser


def confirm(title: str, text: str, on_yes: Callable[[], None], yes_label: str = 'Evet',
            danger: bool = True) -> None:
    with ui.dialog() as dlg, ui.card().classes('w-[420px]'):
        ui.label(title).classes('text-lg font-bold')
        ui.label(text)
        with ui.row().classes('w-full justify-end'):
            ui.button('Vazgeç', on_click=dlg.close).props('flat')

            def yes() -> None:
                dlg.close()
                on_yes()

            ui.button(yes_label, on_click=yes).props('unelevated' + (' color=negative' if danger else ''))
    dlg.open()


def run_safely(fn: Callable, *args, success: str | None = None, **kwargs):  # noqa: ANN002, ANN003, ANN201
    """İş kuralı hatasını (ValueError) bildirim olarak gösterir; başarıda isteğe bağlı mesaj."""
    try:
        result = fn(*args, **kwargs)
    except ValueError as exc:
        ui.notify(str(exc), type='negative')
        return None
    if success:
        ui.notify(success, type='positive')
    return result


def attachments_panel(entity: str, entity_id: object, user: CurrentUser, can_edit: bool) -> None:
    @ui.refreshable
    def listing() -> None:
        items = files.list_for(entity, entity_id)
        if not items:
            ui.label('Dosya yok.').classes('text-grey')
        with ui.list().props('separator dense').classes('w-full max-w-[760px]'):
            for a in items:
                with ui.item():
                    with ui.item_section().props('avatar'):
                        ui.icon('picture_as_pdf' if a.filename.lower().endswith('.pdf') else 'description')
                    with ui.item_section():
                        ui.item_label(a.filename)
                        ui.item_label(f'{boyut(a.size)} · {a.uploaded_by} · {tarih_saat(a.uploaded_at)}') \
                            .props('caption')
                    with ui.item_section().props('side'):
                        with ui.row().classes('gap-0'):
                            ui.button(icon='download', on_click=lambda a=a: ui.download.file(
                                files.absolute(a.stored_path), a.filename)).props('flat round dense')
                            if can_edit:
                                ui.button(icon='delete', on_click=lambda a=a: confirm(
                                    'Dosyayı sil', f'{a.filename} silinsin mi?',
                                    lambda: (files.delete(a.id, user), listing.refresh()))) \
                                    .props('flat round dense color=negative')

    listing()
    if can_edit:
        async def on_upload(e: events.UploadEventArguments) -> None:
            files.attach(entity, entity_id, e.file.name, await e.file.read(), user=user)
            listing.refresh()

        ui.upload(label='Dosya ekle', multiple=True, auto_upload=True, on_upload=on_upload,
                  max_file_size=50_000_000).props('flat bordered').classes('w-full max-w-[760px] mt-2')


def history_panel(entity: str, entity_id: object) -> None:
    rows = []
    for a in audit.recent(200, entity=entity, entity_id=entity_id):
        changes = ''
        if a.changes:
            changes = '; '.join(f'{k}: {v[0]} → {v[1]}' for k, v in json.loads(a.changes).items())
        rows.append({'at': tarih_saat(a.at), 'user': a.username, 'summary': a.summary, 'changes': changes})
    if not rows:
        ui.label('Kayıt geçmişi yok.').classes('text-grey')
        return
    ui.table(columns=[
        {'name': 'at', 'label': 'Zaman', 'field': 'at', 'align': 'left'},
        {'name': 'user', 'label': 'Kullanıcı', 'field': 'user', 'align': 'left'},
        {'name': 'summary', 'label': 'İşlem', 'field': 'summary', 'align': 'left'},
        {'name': 'changes', 'label': 'Değişiklik', 'field': 'changes', 'align': 'left',
         'style': 'white-space: normal; max-width: 480px'},
    ], rows=rows).props('flat dense bordered').classes('w-full')
