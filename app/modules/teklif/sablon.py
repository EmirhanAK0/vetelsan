"""İş şablonları: profteklif ile aynı söz dizimi (+ Vetelsan eklentileri).

    # KÖPEK KAFESİ                  → şablon başlığı
    anahtar: kafes, köpek            → arama/anahtar kelimeler
    gorsel: ...                      → (profteklif uyumluluğu için okunur, kullanılmaz)
    kapsam: Boyut: {encm}x{boycm}cm  → Kapsam ve Ölçüler maddesi (birden çok satır olabilir)
    - 40x40x2mm kutu profil          → Malzeme maddesi
    fiyat: İmalat & İşçilik          → fiyat etiketi
    not: ...                         → not maddesi (birden çok satır olabilir)
    teslimat: 15 iş günü             → (Vetelsan eklentisi) teslimat metni
    stok: M0001 {cevre*3}            → (Vetelsan eklentisi) maliyet için stok kartı ve miktar; PDF'e basılmaz

Süslü parantez içi hesaplanır: {en}, {boy} (metre), {encm}, {boycm}, {alan} (m²), {cevre} (m),
aritmetik (+ - * / parantez) ve yukari(), asagi(), yuvarla(x, basamak), min(), max().
"""
from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass, field

DEFAULT_TEMPLATES = """# KÖPEK KAFESİ
anahtar: köpek kafesi, kafes, barınak, köpek
kapsam: Boyut: {encm}x{boycm}cm, yükseklik 180cm
kapsam: Kapı: 1 adet, kilit dili ve sürgü ile
- 40x40x2mm kutu profil çerçeve
- 5mm galvaniz tel hasır, {alan}m² taban alanı için
- {yukari(en)+1} adet ara dikme
- Menteşe, sürgü ve kilit aksamı
- Elektrostatik toz boya (fırınlanmış)
fiyat: İmalat & İşçilik
teslimat: Sipariş onayından itibaren 15 iş günü
not: Renk seçimi müşteriye aittir (RAL).
not: Montaj ve nakliye hariçtir.

# KEDİ KAFESİ
anahtar: kedi kafesi, kedi
kapsam: Boyut: {encm}x{boycm}cm
kapsam: Raflı, çekmeceli dışkı tepsisi ile
- 20x20x1,5mm kutu profil çerçeve
- 3mm galvaniz tel ızgara
- Paslanmaz çelik dışkı tepsisi
- Elektrostatik toz boya
fiyat: İmalat & İşçilik
teslimat: Sipariş onayından itibaren 10 iş günü
not: Renk seçimi müşteriye aittir (RAL).

# TAŞIMA KAFESİ
anahtar: taşıma kafesi, nakil, transport
kapsam: Boyut: {encm}x{boycm}cm
- 30x30x2mm kutu profil iskelet
- 4mm tel hasır yan yüzeyler
- Sürgülü kapı ve taşıma kolları
- Elektrostatik toz boya
fiyat: İmalat & İşçilik
teslimat: Sipariş onayından itibaren 10 iş günü

# HAYVAN YAKALAMA EKİPMANI
anahtar: yakalama, kapan, yakalama çubuğu
kapsam: Ürün: yakalama çubuğu / kapan
- Paslanmaz çelik gövde
- Çelik halat ve kilitleme mekanizması
- Kaymaz tutamak
fiyat: Ürün bedeli
teslimat: Stoktan / 7 iş günü

# ELEKTROSTATİK TOZ BOYA
anahtar: boya, toz boya, elektrostatik, fırın
kapsam: Boyanacak yüzey: {alan}m²
- Kumlama ile yüzey temizliği
- Elektrostatik toz boya uygulaması
- Fırınlama
fiyat: Boya & İşçilik
not: RAL renk kodu müşteri tarafından belirtilecektir.

# DEMİR KAPI
anahtar: kapı, demir kapı, bahçe kapısı
kapsam: Boyut: {encm}x{boycm}cm
- 60x40x2mm kutu profil kasa
- 20x20mm kutu profil dolgu
- Menteşe ve kilit aksamı
- Elektrostatik toz boya
fiyat: İmalat & Montaj

# KORKULUK İmalatı
anahtar: korkuluk, parmaklık, merdiven
kapsam: Uzunluk: {en}m, yükseklik: {boy}m
- 40x40x2mm kutu profil dikmeler ({yukari(en/1,2)+1} adet)
- 40x20mm kutu profil küpeşte
- Elektrostatik toz boya
fiyat: İmalat & Montaj

# GARAJ Kapama
anahtar: garaj, otopark, araba park, carport
kapsam: Boyut: {encm}x{boycm}cm
- 60x60x2,5mm kutu profil
- 60x60x2,5mm bükümlü {yukari(boy)+1} adet kutu profil
- {en*2}m galvaniz oluk
- {alan}m² beyaz polikarbon
- Alüminyum montaj ekipmanları
- 1m kottan yükseltme ayakları
fiyat: İmalat & İşçilik
not: Çelik aksam istenilen renkte boyanacaktır.

# PERGOLA İmalatı
anahtar: pergola, çardak, gölgelik
kapsam: Boyut: {encm}x{boycm}cm
- 100x100x3mm kutu profil dikmeler
- {cevre}m 100x50x3mm kutu profil kiriş
- {alan}m² polikarbon örtü
- Elektrostatik toz boya
- Montaj ve ankraj ekipmanları
fiyat: İmalat & İşçilik
not: Renk seçimi müşteriye aittir.
"""


@dataclass
class Sablon:
    baslik: str
    anahtarlar: list[str] = field(default_factory=list)
    kapsam: list[str] = field(default_factory=list)
    malzeme: list[str] = field(default_factory=list)
    notlar: list[str] = field(default_factory=list)
    fiyat: str = ''
    teslimat: str = ''
    gorsel: str = ''
    stok: list[tuple[str, str]] = field(default_factory=list)  # (stok kodu, miktar ifadesi)


@dataclass
class Uygulama:
    kapsam: list[str]
    malzeme: list[str]
    notlar: list[str]
    fiyat: str
    teslimat: str
    stok: list[tuple[str, float]]


def parse(text: str) -> list[Sablon]:
    result: list[Sablon] = []
    current: Sablon | None = None
    for raw in (text or '').splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith('#'):
            current = Sablon(baslik=line.lstrip('#').strip())
            result.append(current)
            continue
        if current is None:
            continue
        if line.startswith('-'):
            current.malzeme.append(line[1:].strip())
            continue
        key, sep, value = line.partition(':')
        key = key.strip().lower()
        value = value.strip()
        if not sep:
            current.malzeme.append(line)
        elif key == 'anahtar':
            current.anahtarlar = [k.strip() for k in value.split(',') if k.strip()]
        elif key == 'kapsam':
            current.kapsam.append(value)
        elif key == 'not':
            current.notlar.append(value)
        elif key == 'fiyat':
            current.fiyat = value
        elif key == 'teslimat':
            current.teslimat = value
        elif key == 'gorsel':
            current.gorsel = value
        elif key == 'stok':
            code, _, expr = value.partition(' ')
            current.stok.append((code.strip().upper(), expr.strip() or '1'))
        else:
            current.malzeme.append(line)
    return result


def find(templates: list[Sablon], name: str | None) -> Sablon | None:
    if not name:
        return None
    key = name.casefold().strip()
    return next((t for t in templates if t.baslik.casefold() == key), None)


def match_by_keyword(templates: list[Sablon], text: str) -> Sablon | None:
    low = (text or '').casefold()
    for t in templates:
        if any(k.casefold() in low for k in t.anahtarlar):
            return t
    return None


# ------------------------------------------------------------------ ölçü ve hesap
_OLCU_RE = re.compile(r'^\s*([0-9]+(?:[.,][0-9]+)?)\s*(?:[xX×*]\s*([0-9]+(?:[.,][0-9]+)?))?\s*(cm|m)?\s*$')


def olcu_degiskenleri(olcu: str | None) -> dict[str, float] | None:
    """'5x4', '5,5 x 4', '550x400cm' → {en, boy, encm, boycm, alan, cevre}. Tek sayı: boy = en."""
    if not olcu:
        return None
    m = _OLCU_RE.match(olcu.replace(' ', '') if 'x' in olcu.lower() else olcu)
    if not m:
        return None
    en = float(m.group(1).replace(',', '.'))
    boy = float((m.group(2) or m.group(1)).replace(',', '.'))
    if m.group(3) == 'cm':
        en, boy = en / 100, boy / 100
    return {'en': en, 'boy': boy, 'encm': round(en * 100, 2), 'boycm': round(boy * 100, 2),
            'alan': round(en * boy, 4), 'cevre': round(2 * (en + boy), 4)}


_FUNCS = {
    'yukari': math.ceil, 'asagi': math.floor, 'min': min, 'max': max, 'abs': abs,
    'yuvarla': lambda x, n=0: round(x, int(n)),
}
_BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
           ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}


def hesapla(expr: str, values: dict[str, float]) -> float:
    """Güvenli aritmetik: yalnız sayılar, değişkenler, + - * / ** % // ve izinli fonksiyonlar."""
    expr = re.sub(r'(?<=\d),(?=\d)', '.', expr.strip())  # 2,5 → 2.5 (fonksiyon argüman virgülüne dokunmaz)
    tree = ast.parse(expr, mode='eval')

    def ev(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in values:
                raise ValueError(f'Bilinmeyen değişken: {node.id}')
            return values[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            return _BINOPS[type(node.op)](ev(node.left), ev(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            v = ev(node.operand)
            return -v if isinstance(node.op, ast.USub) else v
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS \
                and not node.keywords:
            return _FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise ValueError('İzin verilmeyen ifade')

    return float(ev(tree))


def sayi_metni(value: float) -> str:
    """7.5 → '7,5'; 20.0 → '20'; 1234.5 → '1234,5' (ölçülerde binlik ayırıcı kullanılmaz)."""
    text = f'{round(value, 2):.2f}'.rstrip('0').rstrip('.')
    return text.replace('.', ',')


_EXPR_RE = re.compile(r'\{([^{}]+)\}')


def doldur(text: str, values: dict[str, float] | None) -> str:
    def repl(m: re.Match) -> str:
        if values is None:
            return '…'
        try:
            return sayi_metni(hesapla(m.group(1), values))
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            return '…'
    return _EXPR_RE.sub(repl, text)


def uygula(sablon: Sablon, olcu: str | None) -> Uygulama:
    values = olcu_degiskenleri(olcu)
    stok: list[tuple[str, float]] = []
    for code, expr in sablon.stok:
        text = expr.strip()
        if text.startswith('{') and text.endswith('}'):
            text = text[1:-1]
        try:
            stok.append((code, round(hesapla(text, values or {}), 4)))
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError):
            continue  # ölçü girilmeden hesaplanamayan satır
    return Uygulama(
        kapsam=[doldur(k, values) for k in sablon.kapsam],
        malzeme=[doldur(k, values) for k in sablon.malzeme],
        notlar=[doldur(k, values) for k in sablon.notlar],
        fiyat=sablon.fiyat,
        teslimat=doldur(sablon.teslimat, values),
        stok=stok,
    )
