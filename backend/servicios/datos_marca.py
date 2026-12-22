"""Borrado de datos de una marca (P12-9).

"Borrar datos de esta marca": elimina el contenido operativo y la boveda
(comentarios, briefs, piezas, publicaciones, tomas, consumos, aprobaciones,
historial, trabajos, paquetes, senales, cuentas de red, preferencias) para no
guardar mas de lo necesario ni conservar datos personales de terceros.

NO borra la identidad de la marca (Marca, Personaje, FichaSonora, Perfiles de
Entrega): eso es la marca en si, no datos personales de comentarios.
"""

from __future__ import annotations

import shutil

from sqlalchemy.orm import Session

from ..idiomas import t
from ..models import (
    Aprobacion,
    Brief,
    Comentario,
    Consumo,
    CuentaRed,
    Historial,
    Paquete,
    PerfilPreferencias,
    Pieza,
    PublicacionTexto,
    Senal,
    Toma,
    Trabajo,
)
from .boveda import _boveda


def borrar_datos_marca(db: Session, marca_id: int, *, idioma: str = "es") -> dict:
    """Borra los datos operativos de la marca. Devuelve el conteo por tabla."""
    modelos = (
        Comentario,
        Senal,
        Brief,
        Pieza,
        PublicacionTexto,
        Toma,
        Consumo,
        Aprobacion,
        Historial,
        Trabajo,
        Paquete,
        CuentaRed,
        PerfilPreferencias,
    )
    borrados: dict[str, int] = {}
    for modelo in modelos:
        borrados[modelo.__tablename__] = db.query(modelo).filter(
            modelo.marca_id == marca_id
        ).delete(synchronize_session=False)

    # La boveda (ancla, vistas, logo, fichas, paquetes) tambien se borra.
    carpeta = _boveda(marca_id)
    if carpeta.exists():
        shutil.rmtree(carpeta, ignore_errors=True)
        borrados["boveda"] = 1

    db.commit()
    return {
        "ok": True,
        "mensaje": t("datos_borrados", idioma),
        "borrados": borrados,
        "total": sum(v for v in borrados.values() if isinstance(v, int)),
    }
