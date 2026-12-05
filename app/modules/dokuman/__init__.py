from app.core.registry import MenuItem, Module

MODULE = Module(
    id='dokuman', name='Doküman Arşivi', icon='folder_open', group='Genel', order=20, planned_phase=6,
    description='Tüm yüklenen dosyalar ve eski PDF tekliflerin/faturaların toplu aktarımı.',
    features=[
        'Kayıtlara bağlı dosyalar, klasör/etiket, PDF önizleme',
        'Toplu PDF aktarımı ve otomatik bilgi çıkarma (profteklif ve e-Fatura PDF\'leri)',
        'Kontrol ekranında düzeltip onaylama, çift aktarım engeli',
    ],
    menu=[MenuItem('Doküman Arşivi', '/dokuman', 'folder_open')],
)
