"""Conectores de red V2 (P11).

Cada conector es un archivo propio. En V1 son vacios: solo nombre y mensaje
"Proximamente". No piden claves, no hacen llamadas, no prometen fechas.

Para agregar un conector nuevo basta: crear UN archivo en `backend/redes/`
(una clase que extienda `ConectorRed`) y registrarlo en `registro.py`.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from .base import ConectorRed, ResultadoConector, fallo


class _ConectorVacio(ConectorRed):
    """Base para conectores que llegan en la V2. Sin logica en V1."""

    disponible_v1 = False
    permisos: list[str] = []
    limites: dict = {}
    exige_revision_app = False
    mensaje_proximamente = "Proximamente"

    def conectar_cuenta(self, db: Session, marca_id: int) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")

    def publicar(self, db, marca_id, pieza_id, texto_id, programacion=None) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")

    def leer_comentarios(self, db, marca_id, publicacion_id) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")

    def responder_comentario(self, db, marca_id, comentario_id, texto) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")

    def leer_metricas(self, db, marca_id, publicacion_id) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")
