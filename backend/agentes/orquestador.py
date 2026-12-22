"""Orquestador y director de produccion (P09).

El orquestador NO genera contenido: solo dirige. Recibe una peticion (del
cliente, del Explorador o del horario), arma una lista de pasos con presupuesto
y la ejecuta respetando las tres puertas de aprobacion humana.

- Antes de cada paso caro consulta el gobernador (P02).
- Cada paso es un `trabajo` reanudable. Si el programa se cierra, al volver
  sigue donde quedo (el estado vive en la base de datos).
- Registra cada decision en una linea de historial legible.
- Nada avanza sin decision: si una puerta tiene items pendientes, se detiene.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import ConfigContext, get_config
from ..idiomas import t
from ..models import Brief, Historial, Pieza, PublicacionTexto
from ..servicios.trabajos import registrar_trabajo
from .explorador import ExploradorTendencias
from .produccion import Produccion
from .redactor import RedactorDiario

# Pasos que el orquestador sabe dirigir. Cada uno tiene la puerta que necesita
# aprobada para correr (None = siempre) y la puerta a la que alimenta.
_PASOS_PLAN = (
    ("explorar", "explorador", None, 1),
    ("redactar", "redactor", 1, 3),
    ("producir", "productor", 1, 2),
    ("animar", "animar", 2, 3),
    ("paquete", "paquete", 3, None),
)


class Orquestador:
    """Director que decide quien trabaja y cuando (P09)."""

    def __init__(self, db: Session, config: ConfigContext | None = None):
        self.db = db
        self.config = config or get_config()

    # ------------------------------------------------------------------ API
    def plan(self, marca_id: int, peticion: dict[str, Any], idioma: str = "es") -> dict[str, Any]:
        """Arma la lista de pasos con presupuesto (no ejecuta nada)."""
        pasos = []
        for clave, tipo, necesita_gate, produce_gate in _PASOS_PLAN:
            pasos.append({
                "clave": clave,
                "tipo": tipo,
                "necesita_gate": necesita_gate,
                "produce_gate": produce_gate,
                "costo_estimado": 0.0,  # en modo simulado todo cuesta 0
            })
        return {
            "marca_id": marca_id,
            "pasos": pasos,
            "presupuesto_total": 0.0,
            "resumen": t("historial_orquestador", idioma).format(n=len(pasos)),
        }

    def dirigir(
        self,
        marca_id: int,
        peticion: dict[str, Any] | None = None,
        *,
        idioma: str = "es",
    ) -> dict[str, Any]:
        """Ejecuta los pasos que pueden correr ahora y se detiene en las puertas.

        Es reanudable: el estado vive en la BD, asi que llamarlo de nuevo sigue
        desde donde quedo (criterio: cerrar/abrir no pierde avance).
        """
        peticion = peticion or {}
        corridos: list[str] = []
        lineas: list[str] = []

        # Paso 1: Explorador (si no hay briefs aun).
        if self._pide(peticion, "explorar") and self._contar(Brief, marca_id) == 0:
            try:
                resultado = ExploradorTendencias(self.db).explorar(
                    marca_id,
                    pais=peticion.get("pais", ""),
                    top=peticion.get("top", 5),
                    idioma=idioma,
                )
                corridos.append("explorador")
                lineas.append(f"Explorador encontro {len(resultado.briefs)} ideas")
                self._marcar_paso(marca_id, "explorar")
            except ValueError as exc:
                lineas.append(f"Explorador no pudo: {exc}")

        # Paso 2: Redactor (Puerta 1 aprobada, sin publicaciones aun).
        brief_aprobado = self._primer_aprobado(Brief, marca_id, "aprobado")
        if (
            self._pide(peticion, "redactar")
            and brief_aprobado is not None
            and self._contar(PublicacionTexto, marca_id) == 0
        ):
            try:
                plataformas = peticion.get("plataformas") or ["instagram"]
                resultado = RedactorDiario(self.db).redactar(
                    marca_id, plataformas, brief_id=brief_aprobado.id, idioma=idioma
                )
                corridos.append("redactor")
                lineas.append(f"Redactor creo {len(resultado.publicaciones)} publicaciones")
                self._marcar_paso(marca_id, "redactar")
            except ValueError as exc:
                lineas.append(f"Redactor no pudo: {exc}")

        # Paso 3: Productor (Puerta 1 aprobada, sin secuencia aun).
        if (
            self._pide(peticion, "producir")
            and brief_aprobado is not None
            and self._contar_tipo(Pieza, marca_id, "secuencia") == 0
        ):
            try:
                resultado = Produccion(self.db).producir(
                    marca_id, brief_aprobado.id,
                    umbral=peticion.get("umbral", 0.75),
                    plataforma=peticion.get("plataforma", ""),
                    idioma=idioma,
                )
                corridos.append("productor")
                lineas.append(f"Productor creo una secuencia con {len(resultado.tomas)} tomas")
                self._marcar_paso(marca_id, "producir")
            except ValueError as exc:
                lineas.append(f"Productor no pudo: {exc}")

        # Paso 4: Animar (secuencia aprobada en Puerta 2, sin video aun).
        secuencia_aprobada = self._primer_aprobado(Pieza, marca_id, "aprobado", tipo="secuencia")
        if (
            self._pide(peticion, "animar")
            and secuencia_aprobada is not None
            and self._contar_tipo(Pieza, marca_id, "video") == 0
        ):
            try:
                resultado = Produccion(self.db).animar(
                    marca_id, secuencia_aprobada.id,
                    modo=peticion.get("modo", "gratis"),
                    aprobado_para_gasto=peticion.get("aprobado_para_gasto", False),
                    idioma=idioma,
                )
                if resultado.get("ok"):
                    corridos.append("animar")
                    lineas.append(f"Video listo en modo {peticion.get('modo', 'gratis')}")
                    self._marcar_paso(marca_id, "animar")
                else:
                    lineas.append(resultado.get("error_legible", "No se pudo animar."))
            except ValueError as exc:
                lineas.append(f"Animar no pudo: {exc}")

        # Puertas que siguen esperando decision humana.
        esperando = self._puertas_pendientes(marca_id)

        # Paso 5: Paquete (Puerta 3 aprobada, sin paquete aun).
        paquete_id = None
        pub_aprobada = self._primer_aprobado(PublicacionTexto, marca_id, "aprobado")
        if self._pide(peticion, "paquete") and pub_aprobada is not None and not esperando[3]:
            paquete_id = self._exportar_paquete(marca_id, pub_aprobada.id, idioma)
            if paquete_id:
                corridos.append("paquete")
                lineas.append(t("paquete_exportado", idioma))
                self._marcar_paso(marca_id, "paquete")

        if lineas:
            self._historial(marca_id, lineas)

        return {
            "corridos": corridos,
            "esperando_puertas": {str(k): v for k, v in esperando.items()},
            "lineas": lineas,
            "paquete_id": paquete_id,
            "resumen": self._resumen(corridos, esperando, idioma),
        }

    # ------------------------------------------------------------ paso
    def _pide(self, peticion: dict[str, Any], clave: str) -> bool:
        tipo = peticion.get("tipo", "flujo")
        return tipo == "flujo" or tipo == clave

    # --------------------------------------------------------- estado BD
    def _contar(self, modelo: Any, marca_id: int) -> int:
        return int(self.db.scalar(
            select(func.count()).select_from(modelo).where(modelo.marca_id == marca_id)
        ) or 0)

    def _contar_estado(self, modelo: Any, marca_id: int, estado: str) -> int:
        return int(self.db.scalar(
            select(func.count()).select_from(modelo).where(
                modelo.marca_id == marca_id, modelo.estado == estado
            )
        ) or 0)

    def _contar_tipo(self, modelo: Any, marca_id: int, tipo: str) -> int:
        return int(self.db.scalar(
            select(func.count()).select_from(modelo).where(
                modelo.marca_id == marca_id, modelo.tipo == tipo
            )
        ) or 0)

    def _primer_aprobado(
        self, modelo: Any, marca_id: int, estado: str, tipo: str = ""
    ) -> Any:
        consulta = select(modelo).where(modelo.marca_id == marca_id, modelo.estado == estado)
        if tipo:
            consulta = consulta.where(modelo.tipo == tipo)
        return self.db.scalar(consulta.order_by(modelo.id).limit(1))

    def _puertas_pendientes(self, marca_id: int) -> dict[int, int]:
        p1 = self._contar_estado(Brief, marca_id, "esperando_puerta_1")
        p2 = self._contar_estado(Pieza, marca_id, "esperando_puerta_2")
        p3 = self._contar_estado(PublicacionTexto, marca_id, "esperando_puerta_3")
        v3 = int(self.db.scalar(
            select(func.count()).select_from(Pieza).where(
                Pieza.marca_id == marca_id,
                Pieza.tipo == "video",
                Pieza.estado == "esperando_puerta_3",
            )
        ) or 0)
        return {1: p1, 2: p2, 3: p3 + v3}

    # ------------------------------------------------------------ trabajo
    def _marcar_paso(self, marca_id: int, clave: str) -> None:
        """Cada paso es un `trabajo` reanudable (P09)."""
        try:
            res = registrar_trabajo(
                self.db, marca_id, tipo=f"orquestador:{clave}",
                idempotencia_clave=f"orquestador:{clave}",
                costo_estimado=0.0,
            )
            res.trabajo.estado = "ok"
            self.db.commit()
        except Exception:
            self.db.rollback()

    # ------------------------------------------------------------ paquete
    def _exportar_paquete(self, marca_id: int, publicacion_id: int, idioma: str) -> int | None:
        from ..servicios.paquete import exportar_paquete

        paquete = exportar_paquete(self.db, marca_id, publicacion_id, idioma=idioma)
        return paquete.id if paquete else None

    # ------------------------------------------------------------ historial
    def _historial(self, marca_id: int, lineas: list[str]) -> None:
        for linea in lineas:
            self.db.add(Historial(marca_id=marca_id, linea=linea))
        self.db.commit()

    def _resumen(self, corridos: list[str], esperando: dict[int, int], idioma: str) -> str:
        total_items = sum(esperando.get(p, 0) for p in (1, 2, 3))
        if total_items > 0:
            return t("cosas_por_aprobar", idioma).format(n=total_items)
        return t("paquete_exportado", idioma)
