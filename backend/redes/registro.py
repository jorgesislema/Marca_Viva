"""Registro de conectores de red (P11).

Agregar un conector nuevo = crear UN archivo en `backend/redes/` y anadirlo a
la lista `CONECTORES`. La pantalla Redes y `v2_conectores.md` leen de aqui.
"""

from __future__ import annotations

from .base import ConectorRed
from .carpeta import ConectorCarpeta
from .facebook import ConectorFacebook
from .instagram import ConectorInstagram
from .tiktok import ConectorTiktok
from .youtube import ConectorYoutube

# Lista de conectores. El "carpeta" es el unico real en V1; el resto son V2.
CONECTORES: list[ConectorRed] = [
    ConectorCarpeta(),
    ConectorYoutube(),
    ConectorInstagram(),
    ConectorFacebook(),
    ConectorTiktok(),
]


def lista_conectores() -> list[dict]:
    """Fichas de todos los conectores (para la pantalla Redes)."""
    return [c.info() for c in CONECTORES]


def obtener_conector(nombre: str) -> ConectorRed | None:
    for c in CONECTORES:
        if c.nombre == nombre:
            return c
    return None
