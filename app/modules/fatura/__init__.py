from app.core.registry import MenuItem, Module

MODULE = Module(
    id='fatura', name='Faturalar', icon='receipt_long', group='Finans', order=10, planned_phase=4,
    description='Başka programda kesilen alış/satış faturalarının kaydı ve ödeme takibi.',
    features=[
        'Alış ve satış faturası kaydı, PDF eki',
        'Ödeme/tahsilat, kısmi ödeme, vade takibi ve uyarıları',
        'Alacak/borç yaşlandırma, KDV özeti',
    ],
    menu=[MenuItem('Faturalar', '/fatura', 'receipt_long')],
)
