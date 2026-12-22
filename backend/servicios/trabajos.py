"""Cola de trabajos y registro de consumo (P01, punto 6).

Idempotencia: si un trabajo ya existe con la misma `idempotencia_clave` y la
misma marca, no se crea un segundo trabajo ni un segundo consumo (no se cobra
dos veces). Un `idempotencia_clave` vacio se trata como "siempre nuevo".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_config
from ..dominio import UNIDADES_CONSUMO
from ..models import Consumo, Trabajo


class ErrorDeDominio(Exception):
    """Error de negocio con mensaje legible para el usuario."""


@dataclass
class ResultadoRegistro:
    trabajo: Trabajo
    creado: bool  # True si se creo trabajo + consumo; False si ya existia.


def registrar_consumo(
    db: Session,
    marca_id: int,
    proveedor: str,
    unidad: str,
    cantidad: float = 1.0,
    costo: float = 0.0,
) -> Consumo:
    """Guarda un gasto. En modo simulado el costo se registra como 0."""
    if unidad not in UNIDADES_CONSUMO:
        raise ErrorDeDominio(f"Unidad de consumo invalida: {unidad!r}")
    if costo < 0:
        raise ErrorDeDominio("El costo no puede ser negativo.")

    # P00-5: en modo simulado no se gasta dinero real.
    costo_efectivo = 0.0 if get_config().modo_simulado else costo

    consumo = Consumo(
        marca_id=marca_id,
        proveedor=proveedor,
        unidad=unidad,
        cantidad=cantidad,
        costo=costo_efectivo,
    )
    db.add(consumo)
    db.flush()
    return consumo


def registrar_trabajo(
    db: Session,
    marca_id: int,
    tipo: str,
    *,
    idempotencia_clave: str = "",
    costo_estimado: float = 0.0,
    aprobado_para_gasto: bool = False,
) -> ResultadoRegistro:
    """Encola un trabajo. Si la clave se repite, no crea duplicados.

    Criterio de P01: repetir un trabajo con la misma clave NO crea un segundo
    registro de consumo.
    """
    if not tipo:
        raise ErrorDeDominio("El tipo de trabajo es obligatorio.")

    if idempotencia_clave:
        existente = db.scalar(
            select(Trabajo).where(
                Trabajo.marca_id == marca_id,
                Trabajo.idempotencia_clave == idempotencia_clave,
            )
        )
        if existente is not None:
            # Ya existe: no se cobra dos veces.
            return ResultadoRegistro(trabajo=existente, creado=False)

    trabajo = Trabajo(
        marca_id=marca_id,
        tipo=tipo,
        estado="en_cola",
        intentos=0,
        costo_estimado=costo_estimado,
        costo_real=0.0,
        aprobado_para_gasto=aprobado_para_gasto,
        idempotencia_clave=idempotencia_clave,
    )
    db.add(trabajo)
    db.flush()

    # Un trabajo nuevo registra su consumo asociado (costo 0 en simulado).
    registrar_consumo(
        db,
        marca_id=marca_id,
        proveedor="interno",
        unidad="token",
        cantidad=0,
        costo=costo_estimado,
    )

    return ResultadoRegistro(trabajo=trabajo, creado=True)
