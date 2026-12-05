"""Excel'e aktarma (openpyxl)."""
from __future__ import annotations

import io
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def to_xlsx(columns: list[tuple[str, str]], rows: list[dict], sheet: str = 'Liste') -> bytes:
    """columns: [(alan, başlık)], rows: dict listesi → xlsx bayt dizisi."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet[:31]
    ws.append([title for _, title in columns])
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill('solid', fgColor='F5C400')
        cell.alignment = Alignment(vertical='center')
    for row in rows:
        ws.append([row.get(field) for field, _ in columns])
    for i, (field, title) in enumerate(columns, start=1):
        width = max([len(str(title))] + [len(str(r.get(field) or '')) for r in rows[:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 60)
        for cell in ws[get_column_letter(i)][1:]:
            if isinstance(cell.value, (datetime, date)):
                cell.number_format = 'DD.MM.YYYY'
            elif isinstance(cell.value, float):
                cell.number_format = '#,##0.00'
    ws.freeze_panes = 'A2'
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
