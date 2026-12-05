"""İlk çalıştırmada varsayılan rol ve tanımların oluşturulması."""
from __future__ import annotations

from sqlmodel import select

from .db import session
from .models import Definition, Role
from .permissions import DEFAULT_ROLES

DEFINITION_KINDS: dict[str, str] = {
    'birim': 'Birimler',
    'kdv': 'KDV oranları',
    'etiket': 'Etiketler',
}

DEFAULT_DEFINITIONS: dict[str, list[tuple[str, float | None]]] = {
    'birim': [('Adet', None), ('Metre', None), ('Boy', None), ('Kg', None), ('m²', None),
              ('Litre', None), ('Paket', None), ('Takım', None), ('Saat', None)],
    'kdv': [('%20', 20), ('%10', 10), ('%1', 1), ('%0', 0)],
    'etiket': [('Acil', None), ('Belediye', None), ('Barınak', None), ('Fason boya', None)],
}


def seed() -> None:
    with session() as s:
        existing = {r.name for r in s.exec(select(Role))}
        for spec in DEFAULT_ROLES:
            if spec['name'] in existing:
                continue
            role = Role(name=spec['name'], description=spec['description'], is_system=spec.get('is_system', False))
            role.set_perms(spec['perms'])
            s.add(role)
        kinds_present = {d.kind for d in s.exec(select(Definition))}
        for kind, items in DEFAULT_DEFINITIONS.items():
            if kind in kinds_present:
                continue
            for i, (name, value) in enumerate(items):
                s.add(Definition(kind=kind, name=name, value=value, sort=i))
        s.commit()
