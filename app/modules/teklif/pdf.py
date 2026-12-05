"""Teklif PDF'i (ReportLab) — profteklif düzeni: logo ve kavisli bant, sağ üstte teklif bilgileri,
sağ kenarda renkli şerit ve dikey adres, her iş kalemi ayrı sayfada."""
from __future__ import annotations

import io
import re
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, PageBreak, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)
from reportlab.platypus.flowables import Flowable

from app.core import files, settings
from app.core.formatting import para, tarih

from .models import KDV_MODLARI, Teklif, TeklifKalem

PAGE_W, PAGE_H = A4
STRIP_W = 14 * mm
DARK = colors.HexColor('#111111')
GREY = colors.HexColor('#6b6b6b')

# ------------------------------------------------------------------ yazı tipi (Türkçe karakterler için)
_FONT_CANDIDATES = [
    ('C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/arialbd.ttf', 'C:/Windows/Fonts/ariali.ttf',
     'C:/Windows/Fonts/arialbi.ttf'),
    ('C:/Windows/Fonts/segoeui.ttf', 'C:/Windows/Fonts/segoeuib.ttf', 'C:/Windows/Fonts/segoeuii.ttf',
     'C:/Windows/Fonts/segoeuiz.ttf'),
    ('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
     '/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf',
     '/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf'),
]
_font_ready: str | None = None


def _font() -> str:
    global _font_ready
    if _font_ready:
        return _font_ready
    for regular, bold, italic, bold_italic in _FONT_CANDIDATES:
        if all(Path(p).exists() for p in (regular, bold, italic, bold_italic)):
            pdfmetrics.registerFont(TTFont('TR', regular))
            pdfmetrics.registerFont(TTFont('TR-Bold', bold))
            pdfmetrics.registerFont(TTFont('TR-Italic', italic))
            pdfmetrics.registerFont(TTFont('TR-BoldItalic', bold_italic))
            pdfmetrics.registerFontFamily('TR', normal='TR', bold='TR-Bold', italic='TR-Italic',
                                          boldItalic='TR-BoldItalic')
            _font_ready = 'TR'
            return _font_ready
    _font_ready = 'Helvetica'  # Türkçe karakterlerde sorun çıkabilir
    return _font_ready


# ------------------------------------------------------------------ editör HTML'i → ReportLab paragrafları
_COLOR_RE = re.compile(r'(?:^|;)\s*(color|background-color)\s*:\s*([^;]+)', re.I)


class _Lines(HTMLParser):
    """Editör HTML'ini satırlara böler; satır içi biçimi (kalın, italik, altı çizili, renk) korur."""
    BLOCK = {'div', 'p', 'li', 'br', 'ul', 'ol', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'blockquote'}
    INLINE = {'b': 'b', 'strong': 'b', 'i': 'i', 'em': 'i', 'u': 'u', 's': 'strike', 'strike': 'strike'}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self.cur = ''
        self.stack: list[str] = []

    def _flush(self) -> None:
        text = self.cur + ''.join(f'</{t.split()[0]}>' for t in reversed(self.stack))
        if re.sub(r'<[^>]+>', '', text).strip():
            self.lines.append(text.strip())
        self.cur = ''.join(f'<{t}>' for t in self.stack)

    def handle_starttag(self, tag, attrs):  # noqa: ANN001, ANN201
        if tag in self.BLOCK:
            self._flush()
            return
        if tag in self.INLINE:
            t = self.INLINE[tag]
        elif tag in ('font', 'span'):
            a = dict(attrs)
            color = a.get('color')
            back = None
            for prop, value in _COLOR_RE.findall(a.get('style') or ''):
                if prop.lower() == 'color':
                    color = value.strip()
                else:
                    back = value.strip()
            parts = []
            if color and _safe_color(color):
                parts.append(f'color="{_safe_color(color)}"')
            if back and _safe_color(back):
                parts.append(f'backColor="{_safe_color(back)}"')
            if not parts:
                self.stack.append('font')
                self.cur += '<font>'
                return
            t = 'font ' + ' '.join(parts)
        else:
            return
        self.stack.append(t)
        self.cur += f'<{t}>'

    def handle_endtag(self, tag):  # noqa: ANN001, ANN201
        if tag in self.BLOCK:
            self._flush()
            return
        want = self.INLINE.get(tag) or ('font' if tag in ('font', 'span') else None)
        if want is None:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i].split()[0] == want:
                closing = self.stack[i:]
                self.cur += ''.join(f'</{t.split()[0]}>' for t in reversed(closing))
                del self.stack[i:]
                self.cur += ''.join(f'<{t}>' for t in closing[1:])
                self.stack.extend(closing[1:])
                break

    def handle_data(self, data):  # noqa: ANN001, ANN201
        self.cur += escape(data)

    def result(self) -> list[str]:
        self._flush()
        return self.lines


def _safe_color(value: str) -> str | None:
    value = value.strip()
    if re.fullmatch(r'#[0-9a-fA-F]{3,8}', value) or re.fullmatch(r'[a-zA-Z]+', value):
        return value
    m = re.fullmatch(r'rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*[\d.]+)?\)', value)
    if m:
        return '#%02x%02x%02x' % tuple(int(x) for x in m.groups())
    return None


def html_lines(value: str) -> list[str]:
    if not value:
        return []
    if '<' not in value:
        return [escape(line.strip()) for line in value.splitlines() if line.strip()]
    parser = _Lines()
    parser.feed(value)
    return parser.result()


def plain_lines(value: str) -> list[str]:
    return [re.sub(r'<[^>]+>', '', line) for line in html_lines(value)]


# ------------------------------------------------------------------ sayfa süslemeleri
class _ItemBand(Flowable):
    """Kalem başlığı: sol kenardan başlayan gri yuvarlatılmış bant."""

    def __init__(self, text: str, font: str) -> None:
        super().__init__()
        self.text, self.font = text, font
        self.height = 9 * mm

    def wrap(self, avail_w, avail_h):  # noqa: ANN001, ANN201
        self.width = avail_w
        return avail_w, self.height + 2 * mm

    def draw(self) -> None:
        c = self.canv
        band_w = min(self.width * 0.72, 125 * mm)
        # Sol kenar sayfa dışına taşırılır: bant sayfanın kenarından başlıyormuş gibi görünür
        c.setFillColor(colors.HexColor('#6f6f6f'))
        c.roundRect(-30 * mm, 0, band_w + 30 * mm, self.height, 4.5 * mm, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont('TR-Bold' if self.font == 'TR' else 'Helvetica-Bold', 11)
        c.drawString(6 * mm, self.height / 2 - 4, self.text)


def _decorate(teklif: Teklif, font: str):  # noqa: ANN202
    accent = colors.HexColor(settings.get('firma.renk') or '#F5C400')
    address = settings.get('firma.adres') or ''
    firm = settings.get('firma.unvan') or ''
    logo_rel = settings.get('firma.logo')
    logo_path = None
    if logo_rel:
        try:
            p = files.absolute(logo_rel)
            logo_path = p if p.exists() else None
        except ValueError:
            pass
    bold = 'TR-Bold' if font == 'TR' else 'Helvetica-Bold'

    def on_page(c, doc) -> None:  # noqa: ANN001
        c.saveState()
        # kavisli bant (sol üstten sağa)
        c.setFillColor(accent)
        p = c.beginPath()
        p.moveTo(0, PAGE_H - 62 * mm)
        p.curveTo(40 * mm, PAGE_H - 22 * mm, 110 * mm, PAGE_H - 6 * mm, 150 * mm, PAGE_H)
        p.lineTo(165 * mm, PAGE_H)
        p.curveTo(115 * mm, PAGE_H - 12 * mm, 45 * mm, PAGE_H - 30 * mm, 0, PAGE_H - 72 * mm)
        p.close()
        c.drawPath(p, stroke=0, fill=1)
        c.setStrokeColor(DARK)
        c.setLineWidth(1.2)
        p2 = c.beginPath()
        p2.moveTo(0, PAGE_H - 76 * mm)
        p2.curveTo(45 * mm, PAGE_H - 34 * mm, 118 * mm, PAGE_H - 15 * mm, 172 * mm, PAGE_H)
        c.drawPath(p2, stroke=1, fill=0)
        # logo
        if logo_path:
            try:
                img = ImageReader(str(logo_path))
                iw, ih = img.getSize()
                box_w, box_h = 62 * mm, 30 * mm
                scale = min(box_w / iw, box_h / ih)
                c.drawImage(img, 14 * mm, PAGE_H - 12 * mm - ih * scale, iw * scale, ih * scale, mask='auto')
            except Exception:  # noqa: BLE001 — bozuk logo PDF'i engellemesin
                pass
        else:
            short = settings.get('firma.kisa_ad') or firm
            c.setFillColor(DARK)
            c.roundRect(14 * mm, PAGE_H - 30 * mm, 46 * mm, 15 * mm, 2 * mm, stroke=0, fill=1)
            c.setFillColor(accent)
            c.setFont(bold, 20)
            c.drawCentredString(37 * mm, PAGE_H - 25 * mm, short[:10])
        # sağ üst bilgiler
        x = PAGE_W - STRIP_W - 68 * mm
        y = PAGE_H - 16 * mm
        rows = [('Teklif No:', teklif.gorunen_no), ('Tarih:', tarih(teklif.tarih).replace('.', '/')),
                ('Müşteri:', teklif.musteri), ('Adres:', teklif.adres)]
        for label, value in rows:
            c.setFillColor(DARK)
            c.setFont(bold, 9.5)
            c.drawString(x, y, label)
            c.setFont(font, 9.5)
            lw = c.stringWidth(label, bold, 9.5) + 2
            text = value or ''
            max_w = 66 * mm - lw
            if c.stringWidth(text, font, 9.5) > max_w:
                while text and c.stringWidth(text + '…', font, 9.5) > max_w:
                    text = text[:-1]
                text += '…'
            c.drawString(x + lw, y, text)
            y -= 5.2 * mm
        # sağ şerit + dikey adres
        c.setFillColor(accent)
        c.rect(PAGE_W - STRIP_W, 0, STRIP_W, PAGE_H, stroke=0, fill=1)
        c.setFillColor(DARK)
        c.translate(PAGE_W - STRIP_W / 2 + 1.2 * mm, 18 * mm)
        c.rotate(90)
        c.setFont(font, 8)
        c.drawString(0, 0, f'{firm} : {address}' if firm else address)
        c.restoreState()
        # sayfa numarası
        c.saveState()
        c.setFont(bold, 8)
        c.setFillColor(DARK)
        c.drawCentredString(PAGE_W - STRIP_W / 2, PAGE_H - 10 * mm, 'SAYFA')
        c.setFont(bold, 11)
        c.drawCentredString(PAGE_W - STRIP_W / 2, PAGE_H - 15 * mm, str(doc.page))
        c.restoreState()

    return on_page


# ------------------------------------------------------------------ belge
def _styles(font: str) -> dict[str, ParagraphStyle]:
    bold = 'TR-Bold' if font == 'TR' else 'Helvetica-Bold'
    return {
        'title': ParagraphStyle('title', fontName=bold, fontSize=17, leading=22, alignment=1, spaceAfter=6),
        'h': ParagraphStyle('h', fontName=bold, fontSize=11, leading=15, spaceBefore=8, spaceAfter=3,
                            leftIndent=12 * mm),
        'body': ParagraphStyle('body', fontName=font, fontSize=10, leading=14, leftIndent=12 * mm,
                               alignment=TA_LEFT),
        'bullet': ParagraphStyle('bullet', fontName=font, fontSize=10, leading=14, leftIndent=18 * mm,
                                 bulletIndent=13 * mm),
        'price': ParagraphStyle('price', fontName=bold, fontSize=12, leading=16, leftIndent=12 * mm),
        'note': ParagraphStyle('note', fontName=font, fontSize=9.5, leading=13, leftIndent=12 * mm,
                               textColor=GREY),
        'cell': ParagraphStyle('cell', fontName=font, fontSize=9.5, leading=12),
        'cellb': ParagraphStyle('cellb', fontName=bold, fontSize=9.5, leading=12),
    }


def price_text(k: TeklifKalem) -> str:
    if not k.tutar:
        return ''
    suffix = {'arti': ' + KDV', 'dahil': ' (KDV Dahil)', 'yok': ''}.get(k.kdv_mod, '')
    return f'{para(k.tutar).replace(" ₺", " TL")}{suffix}'


def build(teklif: Teklif, kalemler: list[TeklifKalem]) -> bytes:
    font = _font()
    st = _styles(font)
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, title=f'Teklif {teklif.gorunen_no}',
                          author=settings.get('firma.unvan') or '', leftMargin=20 * mm,
                          rightMargin=STRIP_W + 12 * mm, topMargin=62 * mm, bottomMargin=18 * mm)
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id='f', leftPadding=0,
                  rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id='p', frames=[frame], onPage=_decorate(teklif, font))])
    title = settings.get('teklif.sayfa_basligi') or 'DETAYLI FİYAT TEKLİFİ'
    story: list = []
    if not kalemler:
        story += [Paragraph(escape(title), st['title']), Spacer(1, 6 * mm)]
    for i, k in enumerate(kalemler, start=1):
        if i > 1:
            story.append(PageBreak())
        story += [Paragraph(escape(title), st['title']), Spacer(1, 3 * mm),
                  _ItemBand(f'{i}. {k.baslik or ""}'.strip(), font), Spacer(1, 3 * mm)]
        for heading, field in (('Kapsam ve Ölçüler', k.kapsam), ('Malzeme', k.malzeme)):
            lines = html_lines(field)
            if lines:
                story.append(Paragraph(heading, st['h']))
                story += [Paragraph(line, st['bullet'], bulletText='●') for line in lines]
        story.append(Paragraph('Teslimat', st['h']))
        story.append(Paragraph(escape(k.teslimat or ''), st['body']))
        story.append(Paragraph(escape(k.fiyat_etiketi or 'Fiyat'), st['h']))
        if price_text(k):
            story.append(Paragraph(escape(price_text(k)), st['price']))
        for line in html_lines(k.notlar):
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(f'<b>Not:</b> {line}', st['note']))
        if k.gorsel:
            try:
                path = files.absolute(k.gorsel)
                if path.exists():
                    img = ImageReader(str(path))
                    iw, ih = img.getSize()
                    scale = min(110 * mm / iw, 75 * mm / ih, 1.5)
                    story += [Spacer(1, 5 * mm), KeepTogether(Image(str(path), iw * scale, ih * scale))]
            except (ValueError, OSError):
                pass
    if teklif.ozet_sayfasi and any(k.tutar for k in kalemler):
        story += [PageBreak(), Paragraph('TEKLİF ÖZETİ', st['title']), Spacer(1, 6 * mm)]
        data = [[Paragraph('#', st['cellb']), Paragraph('İş', st['cellb']), Paragraph('Tutar', st['cellb']),
                 Paragraph('KDV', st['cellb']), Paragraph('Toplam', st['cellb'])]]
        net = vat = gross = 0.0
        for i, k in enumerate(kalemler, start=1):
            n, v, g = k.tutarlar()
            net, vat, gross = net + n, vat + v, gross + g
            vat_text = para(v) if k.kdv_mod != 'yok' else '—'
            data.append([str(i), Paragraph(escape(k.baslik or ''), st['cell']), para(n), vat_text, para(g)])
        data.append(['', Paragraph('<b>GENEL TOPLAM</b>', st['cell']), para(net), para(vat), para(gross)])
        table = Table(data, colWidths=[10 * mm, None, 32 * mm, 28 * mm, 34 * mm], hAlign='LEFT')
        table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), font),
            ('FONTSIZE', (0, 0), (-1, -1), 9.5),
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(settings.get('firma.renk') or '#F5C400')),
            ('ALIGN', (2, 1), (-1, -1), 'RIGHT'),
            ('LINEBELOW', (0, 0), (-1, -2), 0.4, colors.HexColor('#cccccc')),
            ('LINEABOVE', (0, -1), (-1, -1), 1, DARK),
            ('FONTNAME', (2, -1), (-1, -1), 'TR-Bold' if font == 'TR' else 'Helvetica-Bold'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))
        story += [table, Spacer(1, 8 * mm)]
        if teklif.gecerlilik_gun:
            story.append(Paragraph(f'Bu teklif {teklif.gecerlilik_gun} gün geçerlidir.', st['body']))
    doc.build(story)
    return buf.getvalue()


def filename(teklif: Teklif) -> str:
    safe = re.sub(r'[^0-9A-Za-zÇĞİÖŞÜçğıöşü _-]', '', teklif.musteri or '').strip().replace(' ', '_')[:40]
    return f'Teklif_{teklif.gorunen_no}{"_" + safe if safe else ""}.pdf'


__all__ = ['build', 'filename', 'html_lines', 'plain_lines', 'price_text', 'KDV_MODLARI']
