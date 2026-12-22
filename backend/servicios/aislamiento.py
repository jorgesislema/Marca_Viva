"""Aislamiento por marca (P01, punto 5).

Todo registro lleva `marca_id` y ninguna consulta puede leer datos de otra
marca. Este modulo concentra la unica forma permitida de filtrar por marca,
para que no se escape un `where` suelto en el resto del codigo.
"""

from __future__ import annotations

from typing import TypeVar

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from ..database import Base

T = TypeVar("T", bound=Base)


def por_marca(modelo: type[T], marca_id: int) -> Select[tuple[T]]:
    """Select ya filtrado por marca. Uso: `db.scalars(por_marca(Pieza, 1))`."""
    return select(modelo).where(modelo.marca_id == marca_id)  # type: ignore[attr-defined]


def contar_por_marca(db: Session, modelo: type[T], marca_id: int) -> int:
    """Cuenta registros de una marca sin tocar los de las demas."""
    from sqlalchemy import func

    return db.scalar(
        select(func.count()).select_from(modelo).where(modelo.marca_id == marca_id)  # type: ignore[attr-defined]
    ) or 0
