"""Interfaz "Conector de Red" (P11).

Es el contrato que en la V2 permitira conectar YouTube, Instagram, TikTok y
Facebook agregando piezas (un conector por archivo), no rehaciendo el programa.

Las 5 acciones de un conector:
- conectar_cuenta(marca_id)
- publicar(pieza_id, texto_id, programacion)
- leer_comentarios(publicacion_id)
- responder_comentario(comentario_id, texto)
- leer_metricas(publicacion_id)

En V1 solo "carpeta" esta implementado (publicar = exportar a `salidas/`). El
resto de conectores son vacios: solo nombre y mensaje "Proximamente".
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy.orm import Session


@dataclass
class ResultadoConector:
    """Resultado de una accion de un conector de red."""

    ok: bool
    proveedor: str = ""
    error_legible: str = ""
    datos: dict[str, Any] = field(default_factory=dict)


def exito(proveedor: str, **datos: Any) -> ResultadoConector:
    return ResultadoConector(ok=True, proveedor=proveedor, datos=datos)


def fallo(proveedor: str, error: str, **datos: Any) -> ResultadoConector:
    return ResultadoConector(ok=False, proveedor=proveedor, error_legible=error, datos=datos)


class ConectorRed(ABC):
    """Contrato de un conector de red. Cada conector es UN archivo."""

    # Identificador unico (ej: "carpeta", "youtube") y nombre visible.
    nombre: str = ""
    nombre_mostrado: str = ""
    # True si tiene logica real en V1. False = "Proximamente".
    disponible_v1: bool = False
    # True si el flujo (autorizacion/publicacion/lectura) ya esta preparado y
    # se puede probar en modo simulado (V2, sin llamadas reales).
    preparado_v2: bool = False
    # Lo que pide a la persona (permisos de la red).
    permisos: list[str] = field(default_factory=list) if False else []
    # Limites de la red (caracteres, formato, duracion...).
    limites: dict[str, Any] = {}
    # Si la red exige revision de la app antes de publicar.
    exige_revision_app: bool = False
    # Mensaje fijo cuando no esta disponible en V1.
    mensaje_proximamente: str = "Proximamente"

    @abstractmethod
    def conectar_cuenta(self, db: Session, marca_id: int) -> ResultadoConector:
        """Guarda el acceso a la cuenta. En V1 devuelve "no disponible"."""

    @abstractmethod
    def publicar(
        self,
        db: Session,
        marca_id: int,
        pieza_id: int,
        texto_id: int,
        programacion: dict[str, Any] | None = None,
    ) -> ResultadoConector:
        """Publica una pieza con su texto. En V1 "carpeta" exporta a salidas/."""

    @abstractmethod
    def leer_comentarios(self, db: Session, marca_id: int, publicacion_id: int) -> ResultadoConector:
        """Lee los comentarios de una publicacion. V1: no disponible."""

    @abstractmethod
    def responder_comentario(
        self, db: Session, marca_id: int, comentario_id: int, texto: str
    ) -> ResultadoConector:
        """Responde un comentario. V1: no disponible."""

    @abstractmethod
    def leer_metricas(self, db: Session, marca_id: int, publicacion_id: int) -> ResultadoConector:
        """Lee metricas de una publicacion. V1: no disponible."""

    def info(self) -> dict[str, Any]:
        """Ficha del conector (para la pantalla Redes y `v2_conectores.md`)."""
        return {
            "nombre": self.nombre,
            "nombre_mostrado": self.nombre_mostrado,
            "disponible_v1": self.disponible_v1,
            "preparado_v2": self.preparado_v2,
            "permisos": list(self.permisos),
            "limites": dict(self.limites),
            "exige_revision_app": self.exige_revision_app,
            "mensaje_proximamente": self.mensaje_proximamente,
        }
