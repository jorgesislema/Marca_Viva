"""Cadenas de respaldo de proveedores (P02).

Si un proveedor falla 2 veces seguidas se prueba el siguiente de la misma
lista (si hay). El cambio se registra en `cambios`. El cliente solo ve el
aviso cuando no queda ninguno (`avisos`).

La fabrica elige adaptadores simulados cuando `MODO_SIMULADO=true` y reales
en caso contrario. Regla P00-1: cambiar de proveedor = tocar esta fabrica.
"""

from __future__ import annotations

from typing import Any

from ..config import get_config
from .base import AdaptadorBase, Resultado
from .reales import REALES_POR_TIPO
from .simulados import SIMULADOS_POR_TIPO

TIPOS = ("texto", "imagen", "video", "voz", "subtitulos", "vision")


class CadenaDeRespaldo:
    """Lista ordenada de adaptadores para un tipo de tarea."""

    def __init__(self, tipo: str, adaptadores: list[AdaptadorBase], umbral_fallos: int = 2):
        self.tipo = tipo
        self.adaptadores = adaptadores
        self.umbral = umbral_fallos
        self.activo_idx = 0
        self.fallos_consecutivos = 0
        self.cambios: list[str] = []
        self.avisos: list[str] = []

    @property
    def activo(self) -> AdaptadorBase | None:
        return self.adaptadores[self.activo_idx] if self.adaptadores else None

    def ejecutar(self, **kwargs: Any) -> Resultado:
        if not self.adaptadores:
            return Resultado(
                ok=False,
                proveedor="ninguno",
                error_legible=f"No hay adaptadores configurados para {self.tipo}.",
            )
        while True:
            adaptador = self.activo
            resultado = adaptador.ejecutar(**kwargs)
            if resultado.ok:
                self.fallos_consecutivos = 0
                return resultado

            self.fallos_consecutivos += 1
            if self.fallos_consecutivos < self.umbral:
                return resultado  # aun no se agota el proveedor actual

            # Se agoto el proveedor actual: pasar al siguiente si existe.
            if self.activo_idx + 1 < len(self.adaptadores):
                anterior = adaptador.proveedor
                self.activo_idx += 1
                self.fallos_consecutivos = 0
                self.cambios.append(
                    f"{self.tipo}: {anterior} -> {self.activo.proveedor}"
                )
                continue

            # No queda ninguno: el cliente ve el aviso.
            self.avisos.append(resultado.error_legible)
            return resultado


def _construir(tipo: str) -> CadenaDeRespaldo:
    cfg = get_config()
    if cfg.modo_simulado:
        clases = [SIMULADOS_POR_TIPO[tipo]]
    else:
        clases = REALES_POR_TIPO.get(tipo, [])
    return CadenaDeRespaldo(tipo, [clase() for clase in clases])


_cadenas: dict[str, CadenaDeRespaldo] = {}


def get_cadena(tipo: str) -> CadenaDeRespaldo:
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de adaptador desconocido: {tipo!r}")
    if tipo not in _cadenas:
        _cadenas[tipo] = _construir(tipo)
    return _cadenas[tipo]


def reset_cadenas() -> None:
    """Solo para pruebas: descarta el estado de fallos y cambios."""
    _cadenas.clear()
