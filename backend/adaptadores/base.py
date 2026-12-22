"""Contrato comun de adaptadores (P02, tabla de contratos).

Todos los adaptadores devuelven la MISMA forma: `ok`, `error_legible`,
`costo`, `proveedor` y un dict `datos` con el contenido especifico
(texto, ruta, puntajes, etc.). Regla P00-1: cambiar de proveedor = un archivo.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Resultado:
    """Salida unica de cualquier adaptador.

    `datos` lleva el payload del contrato:
    - texto:     {"texto": str, "tokens_usados": int}
    - imagen:    {"ruta": str}
    - video:     {"ruta": str}
    - voz:       {"ruta": str}
    - subtitulos:{"subtitulos": [{"inicio": float, "fin": float, "texto": str}]}
    - vision:    {"puntajes": {rasgo: float}, "motivo": str}
    """

    ok: bool
    proveedor: str
    costo: float = 0.0
    error_legible: str = ""
    datos: dict[str, Any] = field(default_factory=dict)


def exito(proveedor: str, costo: float = 0.0, **datos: Any) -> Resultado:
    return Resultado(ok=True, proveedor=proveedor, costo=costo, datos=datos)


def fallo(proveedor: str, error_legible: str, **datos: Any) -> Resultado:
    return Resultado(
        ok=False,
        proveedor=proveedor,
        error_legible=error_legible,
        datos=datos,
    )


class AdaptadorBase(ABC):
    """Un proveedor concreto para un tipo de tarea (texto, imagen, video...)."""

    #: tipo de tarea: "texto" | "imagen" | "video" | "voz" | "subtitulos" | "vision"
    tipo: str = ""
    #: nombre visible del proveedor (para consumo y trazabilidad)
    proveedor: str = ""
    #: orden en la cadena de respaldo (menor = preferido)
    orden: int = 0

    @abstractmethod
    def ejecutar(self, **kwargs: Any) -> Resultado:
        """Ejecuta el paso. NUNCA lanza excepciones de proveedor: devuelve
        `ok=False` con `error_legible` (P02, criterio de listo)."""

    def costo_estimado(self, **kwargs: Any) -> float:
        """Costo estimado del paso (para el gobernador). Por defecto 0."""
        return 0.0

    def disponible(self) -> bool:
        """True si hay configuracion para este proveedor."""
        return True
