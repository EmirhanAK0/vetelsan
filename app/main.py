"""Uygulamayı başlatır: `python -m app.main` veya baslat.bat"""
from __future__ import annotations

import asyncio
import logging
import os
import sys

# Komut satırı: --veri <klasör> (farklı veri klasörü), --tarayici-yok
if '--veri' in sys.argv:
    os.environ['VETELSAN_DATA'] = sys.argv[sys.argv.index('--veri') + 1]
if '--tarayici-yok' in sys.argv:
    os.environ['VETELSAN_NO_BROWSER'] = '1'

from nicegui import app, ui  # noqa: E402

from app.core import backup, config  # noqa: E402
from app.core.bootstrap import bootstrap  # noqa: E402
from app.core.pages import register_pages  # noqa: E402

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s: %(message)s')
log = logging.getLogger('vetelsan')

bootstrap()
register_pages()


async def _backup_loop() -> None:
    while True:
        try:
            path = await asyncio.to_thread(backup.auto_backup_if_due)
            if path:
                log.info('Otomatik yedek alındı: %s', path.name)
        except Exception:  # noqa: BLE001
            log.exception('Otomatik yedek alınamadı')
        await asyncio.sleep(3600)


app.on_startup(lambda: asyncio.create_task(_backup_loop()))

if __name__ in {'__main__', '__mp_main__'}:
    ui.run(
        title=config.APP_NAME,
        host=config.HOST,
        port=config.PORT,
        language='tr',
        favicon='🗂️',
        storage_secret=config.storage_secret(),
        reload=os.environ.get('VETELSAN_DEV') == '1',
        show=os.environ.get('VETELSAN_NO_BROWSER') != '1',
        show_welcome_message=True,
    )
