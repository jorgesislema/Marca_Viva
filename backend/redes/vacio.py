"""Conectores de red V2 (P11, preparados sin conectar).

Cada conector es un archivo propio. El flujo (autorizacion, publicacion,
lectura de comentarios y metricas) ya esta PREPARADO y se puede probar en
modo simulado SIN llamar a ninguna red: guarda el token cifrado con
`APP_SECRET` y devuelve datos simulados (sin inventar comentarios ni metricas).

En modo real (con claves en `.env`) aun NO estan habilitados: las llamadas
reales se marcan con el mensaje "VERIFICAR contra la documentacion oficial el
dia de construir" (ver `docs_internas/v2_conectores.md`). Nunca se piden
claves, no se hacen llamadas reales y no se prometen fechas.

Para agregar un conector nuevo basta: crear UN archivo en `backend/redes/`
(una clase que extienda `ConectorRed`) y registrarlo en `registro.py`.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..config import get_config
from ..models import PublicacionTexto
from .base import ConectorRed, ResultadoConector, exito, fallo
from .oauth import credenciales_de, url_autorizacion
from .tokens import guardar_conexion


class _ConectorVacio(ConectorRed):
    """Base de los conectores V2. Flujo simulado, sin llamadas reales."""

    disponible_v1 = False
    preparado_v2 = True
    permisos: list[str] = []
    limites: dict = {}
    exige_revision_app = False
    mensaje_proximamente = "Proximamente"

    # ------------------------------------------------------------- internos
    def _simulado(self) -> bool:
        """Solo se ejecuta el flujo simulado; el real queda marcado VERIFICAR."""
        return get_config().settings.modo_simulado

    def _verificar(self, accion: str) -> ResultadoConector:
        return fallo(
            self.nombre,
            "verificar_v2_real",
            accion=accion,
        )

    def _revisar_publicacion(
        self, db: Session, marca_id: int, texto_id: int
    ) -> tuple[PublicacionTexto | None, ResultadoConector | None]:
        """P11-7: exige Puerta 3 aprobada + interruptor 'Hecho con IA' definido."""
        pub = db.get(PublicacionTexto, texto_id)
        if pub is None or pub.marca_id != marca_id:
            return None, fallo(self.nombre, "pub_no_encontrada")
        if pub.estado != "aprobado":
            return None, fallo(self.nombre, "pub_no_aprobada")
        hecho = (pub.detalle or {}).get("hecho_con_ia")
        if hecho is None:
            return None, fallo(self.nombre, "pub_sin_ia")
        return pub, None

    # ------------------------------------------------------------- acciones
    def conectar_cuenta(self, db: Session, marca_id: int) -> ResultadoConector:
        if not self._simulado():
            # Esqueleto de integracion real (V2): NO se llama a ninguna red.
            # Si hay credenciales + redirect URI, se entrega la URL de
            # consentimiento; si falta algo, un mensaje claro (sin inventar).
            cfg = get_config().settings
            cid, csec = credenciales_de(cfg, self.nombre)
            if not cid or not csec:
                return fallo(self.nombre, "sin_credenciales_v2")
            redirect = (cfg.marcaviva_redirect_uri or "").strip()
            if not redirect:
                return fallo(self.nombre, "sin_redirect_uri")
            url = url_autorizacion(self.nombre, cid, redirect, estado=f"marca:{marca_id}")
            return exito(
                self.nombre,
                url_autorizacion=url,
                estado="pendiente_autorizacion",
                real=True,
            )
        # Simulado: se guarda un token de prueba CIFRADO (nunca texto plano).
        token = f"token-simulado-{self.nombre}"
        cuenta = guardar_conexion(db, marca_id, self.nombre, token=token)
        return exito(
            self.nombre,
            cuenta_id=cuenta.id,
            estado="conectada",
            simulada=True,
        )

    def publicar(
        self,
        db: Session,
        marca_id: int,
        pieza_id: int,
        texto_id: int,
        programacion: dict[str, Any] | None = None,
    ) -> ResultadoConector:
        pub, error = self._revisar_publicacion(db, marca_id, texto_id)
        if error is not None:
            return error
        if not self._simulado():
            return self._verificar("publicar")
        # Idempotente: si ya se publico en esta red, se reutiliza el id.
        detalle = dict(pub.detalle or {})
        publicadas = dict(detalle.get("publicaciones_externas") or {})
        pid = publicadas.get(self.nombre)
        if pid is None:
            pid = f"{self.nombre}-{pub.id}"
            publicadas[self.nombre] = pid
            detalle["publicaciones_externas"] = publicadas
            pub.detalle = detalle
            db.commit()
        return exito(
            self.nombre,
            publicacion_id=pid,
            publico_en_red=True,
            programado=bool(programacion),
            simulada=True,
        )

    def leer_comentarios(self, db: Session, marca_id: int, publicacion_id: int) -> ResultadoConector:
        if not self._simulado():
            return self._verificar("leer_comentarios")
        # Simulado: no hay comentarios reales; no se inventan datos (P00-12).
        return exito(self.nombre, comentarios=[], simulada=True)

    def responder_comentario(
        self, db: Session, marca_id: int, comentario_id: int, texto: str
    ) -> ResultadoConector:
        if not self._simulado():
            return self._verificar("responder")
        # Simulado: se registra la accion sin llamar a la red.
        return exito(self.nombre, comentario_id=comentario_id, respondido=True, simulada=True)

    def leer_metricas(self, db: Session, marca_id: int, publicacion_id: int) -> ResultadoConector:
        if not self._simulado():
            return self._verificar("leer_metricas")
        # Simulado: sin metricas reales; no se inventan datos (P00-12).
        return exito(self.nombre, metricas={}, simulada=True)
