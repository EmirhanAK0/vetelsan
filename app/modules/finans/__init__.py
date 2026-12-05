from app.core.registry import MenuItem, Module

MODULE = Module(
    id='finans', name='Ciro ve Finans', icon='insights', group='Finans', order=20, planned_phase=4,
    description='Ciro, gelir-gider ve nakit akışı grafikleri.',
    features=[
        'Satış faturalarından otomatik ciro',
        'Gider kayıtları, kasa/banka hareketleri',
        'Aylık/yıllık ciro ve gelir-gider grafikleri, hedef takibi',
    ],
    menu=[MenuItem('Ciro ve Finans', '/finans', 'insights')],
)
