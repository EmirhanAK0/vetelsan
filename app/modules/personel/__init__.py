from app.core.registry import MenuItem, Module

MODULE = Module(
    id='personel', name='Personel', icon='badge', group='İnsan Kaynakları', order=10, planned_phase=5,
    description='Personel kartları, puantaj (tek sorumlu girişi) ve izin yönetimi.',
    features=[
        'Personel kartı ve belgeler (geçerlilik uyarısı)',
        'Günlük giriş-çıkış ekranı: tüm personel tek listede, toplu işaretleme',
        'Aylık puantaj, fazla mesai, Excel çıktısı',
        'İzin kaydı → onay, yıllık izin hakedişi ve bakiye',
    ],
    menu=[MenuItem('Personel', '/personel', 'badge')],
)
