from app.core.registry import MenuItem, Module

MODULE = Module(
    id='isler', name='İşler / Üretim', icon='precision_manufacturing', group='Operasyon', order=20,
    planned_phase=3,
    description='Kafes üretimi, yakalama ekipmanı, fason boya, demir doğrama ve montaj işleri.',
    features=[
        'Teklif → iş dönüşümü',
        'Durum akışı: Sipariş → Kesim → Kaynak → Boya → Montaj → Teslim',
        'İşe harcanan malzeme ve işçilik, maliyet/kâr özeti',
        'Liste, kanban ve takvim görünümleri',
    ],
    menu=[MenuItem('İşler / Üretim', '/isler', 'precision_manufacturing')],
)
