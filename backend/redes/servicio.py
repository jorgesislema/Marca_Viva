"""Servicio de conectores de red (P11).

Une el registro de conectores con el cifrado de tokens y la regla P11-7
(Puerta 3 aprobada + interruptor "Hecho con IA" definido). No hace llamadas
a ninguna red; solo delega al conector correspondiente.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from .base import ResultadoConector
from .registro import lista_conectores, obtener_conector
from .tokens import estado_conexiones


class ErrorDeRed(Exception):
    """Error de negocio con mensaje legible."""


def conectores_con_estado(db: Session, marca_id: int) -> list[dict[str, Any]]:
    """Fichas de conectores + su estado de conexion para la marca."""
    estados = estado_conexiones(db, marca_id)
    salida = []
    for info in lista_conectores():
        salida.append({**info, "estado": estados.get(info["nombre"], "no_conectada")})
    return salida


def conectar_cuenta(db: Session, marca_id: int, conector: str) -> ResultadoConector:
    c = obtener_conector(conector)
    if c is None:
        raise ErrorDeRed(f"Conector desconocido: {conector}")
    if not (c.disponible_v1 or c.preparado_v2):
        return ResultadoConector(ok=False, proveedor=conector, error_legible="no_disponible_v1")
    return c.conectar_cuenta(db, marca_id)


def publicar(
    db: Session,
    marca_id: int,
    conector: str,
    pieza_id: int,
    texto_id: int,
    programacion: dict[str, Any] | None = None,
) -> ResultadoConector:
    c = obtener_conector(conector)
    if c is None:
        raise ErrorDeRed(f"Conector desconocido: {conector}")
    if not (c.disponible_v1 or c.preparado_v2):
        return ResultadoConector(ok=False, proveedor=conector, error_legible="no_disponible_v1")
    return c.publicar(db, marca_id, pieza_id, texto_id, programacion)


def leer_comentarios(db: Session, marca_id: int, conector: str, publicacion_id: int) -> ResultadoConector:
    c = obtener_conector(conector)
    if c is None:
        raise ErrorDeRed(f"Conector desconocido: {conector}")
    if not (c.disponible_v1 or c.preparado_v2):
        return ResultadoConector(ok=False, proveedor=conector, error_legible="no_disponible_v1")
    return c.leer_comentarios(db, marca_id, publicacion_id)


def responder_comentario(
    db: Session, marca_id: int, conector: str, comentario_id: int, texto: str
) -> ResultadoConector:
    c = obtener_conector(conector)
    if c is None:
        raise ErrorDeRed(f"Conector desconocido: {conector}")
    if not (c.disponible_v1 or c.preparado_v2):
        return ResultadoConector(ok=False, proveedor=conector, error_legible="no_disponible_v1")
    return c.responder_comentario(db, marca_id, comentario_id, texto)


def leer_metricas(db: Session, marca_id: int, conector: str, publicacion_id: int) -> ResultadoConector:
    c = obtener_conector(conector)
    if c is None:
        raise ErrorDeRed(f"Conector desconocido: {conector}")
    if not (c.disponible_v1 or c.preparado_v2):
        return ResultadoConector(ok=False, proveedor=conector, error_legible="no_disponible_v1")
    return c.leer_metricas(db, marca_id, publicacion_id)
