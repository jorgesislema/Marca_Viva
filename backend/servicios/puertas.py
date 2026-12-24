"""Puertas de aprobacion humana (P09).

Tres puertas donde el cliente siempre decide. Nada avanza sin decision.

| Puerta | Pregunta                                    | Pantalla            |
|--------|---------------------------------------------|---------------------|
| 1 Idea | "Estas ideas encajan con tu marca..."       | Bandeja diaria      |
| 2 Pieza| "Asi se ve tu personaje. Aprobado?"         | Tira de miniaturas  |
| 3 Publicacion | "Lo exportamos ahora o lo programamos?" | Tarjeta de texto + pieza |

Reglas:
- Cada decision se guarda en `aprobacion` con fecha y usuario.
- Un rechazo pide motivo opcional (botones rapidos). Los rechazos alimentan
  `perfil_preferencias`.
- Sin respuesta: 1 recordatorio y expira a las `PUERTA_EXPIRA_HORAS`. Nunca se
  produce ni publica en silencio.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import ConfigContext, get_config
from ..idiomas import t
from ..models import (
    Aprobacion,
    Brief,
    Historial,
    PerfilPreferencias,
    Pieza,
    PublicacionTexto,
    Senal,
    Toma,
)

# Botones rapidos de rechazo (P09). El motivo es opcional; estos son los que
# el cliente puede tocar sin escribir.
MOTIVOS_RAPIDOS = (
    "No va con mi marca",
    "Ya lo publique",
    "Mal momento",
    "Otro",
)

# Objetos que se pueden aprobar/rechazar en cada puerta.
_PUERTA_OBJETOS = {
    1: ("brief",),
    2: ("pieza", "toma"),
    3: ("publicacion", "video"),
}

# Estados en los que un objeto esta esperando decision en su puerta.
_ESTADOS_ESPERA = {
    "brief": "esperando_puerta_1",
    "pieza": "esperando_puerta_2",
    "toma": "esperando_puerta_2",
    "publicacion": "esperando_puerta_3",
    "video": "esperando_puerta_3",
}


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


class Puertas:
    """Decisiones humanas en las tres puertas (P09)."""

    def __init__(self, db: Session, config: ConfigContext | None = None):
        self.db = db
        self.config = config or get_config()

    # ------------------------------------------------------------- consultas
    def pendientes(self, marca_id: int, puerta: int, idioma: str = "es") -> dict[str, Any]:
        """Lista lo que espera decision en una puerta, con su pregunta."""
        if puerta not in _PUERTA_OBJETOS:
            raise ValueError(f"Puerta invalida: {puerta}")

        items: list[dict[str, Any]] = []
        if puerta == 1:
            items = self._pendientes_briefs(marca_id)
        elif puerta == 2:
            items = self._pendientes_piezas(marca_id) + self._pendientes_tomas(marca_id)
        else:
            items = self._pendientes_publicaciones(marca_id) + self._pendientes_videos(marca_id)

        pregunta = t(f"puerta_{puerta}_pregunta", idioma)
        return {"puerta": puerta, "pregunta": pregunta, "items": items}

    def _pendientes_briefs(self, marca_id: int) -> list[dict[str, Any]]:
        briefs = self.db.scalars(
            select(Brief).where(
                Brief.marca_id == marca_id, Brief.estado == "esperando_puerta_1"
            ).order_by(Brief.id)
        ).all()
        salida = []
        for b in briefs:
            self._asegurar_puerta_desde(b)
            salida.append(self._brief_item(b))
        return salida

    def _pendientes_piezas(self, marca_id: int) -> list[dict[str, Any]]:
        piezas = self.db.scalars(
            select(Pieza).where(
                Pieza.marca_id == marca_id, Pieza.estado == "esperando_puerta_2"
            ).order_by(Pieza.id)
        ).all()
        salida = []
        for p in piezas:
            self._asegurar_puerta_desde(p)
            salida.append(self._pieza_item(p))
        return salida

    def _pendientes_tomas(self, marca_id: int) -> list[dict[str, Any]]:
        # Solo las tomas que estan esperando (pasa/escalada) de secuencias en
        # Puerta 2. Las ya aprobadas/rechazadas no aparecen.
        tomas = self.db.scalars(
            select(Toma).where(
                Toma.marca_id == marca_id,
                Toma.estado.in_(["pasa", "escalada"]),
            ).order_by(Toma.pieza_id, Toma.numero)
        ).all()
        return [self._toma_item(to) for to in tomas]

    def _pendientes_publicaciones(self, marca_id: int) -> list[dict[str, Any]]:
        pubs = self.db.scalars(
            select(PublicacionTexto).where(
                PublicacionTexto.marca_id == marca_id,
                PublicacionTexto.estado == "esperando_puerta_3",
            ).order_by(PublicacionTexto.id)
        ).all()
        salida = []
        for p in pubs:
            self._asegurar_puerta_desde(p)
            salida.append(self._publicacion_item(p))
        return salida

    def _pendientes_videos(self, marca_id: int) -> list[dict[str, Any]]:
        videos = self.db.scalars(
            select(Pieza).where(
                Pieza.marca_id == marca_id,
                Pieza.tipo == "video",
                Pieza.estado == "esperando_puerta_3",
            ).order_by(Pieza.id)
        ).all()
        salida = []
        for v in videos:
            self._asegurar_puerta_desde(v)
            salida.append(self._video_item(v))
        return salida

    # ------------------------------------------------------------- items
    def _brief_item(self, b: Brief) -> dict[str, Any]:
        detalle = b.detalle or {}
        # P00-9 / P13: la señal de origen (fuente, fecha, enlace) llega a la
        # bandeja de Puerta 1 para poder citarla siempre.
        senal = self.db.get(Senal, b.senal_id) if b.senal_id else None
        return {
            "objeto_tipo": "brief",
            "objeto_id": b.id,
            "titulo": b.titulo,
            "estado": b.estado,
            "resumen": detalle.get("porque_encaja", ""),
            "puntaje": detalle.get("puntaje"),
            "fuente": senal.fuente if senal else "",
            "fecha": senal.fecha.isoformat() if senal and senal.fecha else None,
            "enlace": senal.enlace if senal else "",
            "caduca_en": b.caduca_en.isoformat() if b.caduca_en else None,
            "recordatorio_enviado": b.recordatorio_enviado,
            "puerta_desde": b.puerta_desde.isoformat() if b.puerta_desde else None,
        }

    def _pieza_item(self, p: Pieza) -> dict[str, Any]:
        detalle = p.detalle or {}
        titulo = detalle.get("titulo") or detalle.get("plataforma") or p.tipo
        return {
            "objeto_tipo": "pieza",
            "objeto_id": p.id,
            "titulo": titulo,
            "estado": p.estado,
            "resumen": detalle.get("resumen", ""),
            "ruta": p.ruta,
            "tipo": p.tipo,
            "recordatorio_enviado": p.recordatorio_enviado,
            "puerta_desde": p.puerta_desde.isoformat() if p.puerta_desde else None,
        }

    def _toma_item(self, to: Toma) -> dict[str, Any]:
        return {
            "objeto_tipo": "toma",
            "objeto_id": to.id,
            "titulo": f"Toma {to.numero}",
            "estado": to.estado,
            "resumen": to.escena,
            "ruta": to.keyframe_ruta,
            "pieza_id": to.pieza_id,
            "puntajes": to.puntajes or {},
            "recordatorio_enviado": False,
            "puerta_desde": None,
        }

    def _publicacion_item(self, p: PublicacionTexto) -> dict[str, Any]:
        detalle = p.detalle or {}
        hora = detalle.get("hora_sugerida", "")
        return {
            "objeto_tipo": "publicacion",
            "objeto_id": p.id,
            "titulo": f"Publicacion {p.plataforma} ({p.version})",
            "estado": p.estado,
            "resumen": p.texto[:120],
            "texto": p.texto,
            "hashtags": p.hashtags or [],
            "plataforma": p.plataforma,
            "version": p.version,
            "hora_sugerida": hora,
            "recordatorio_enviado": p.recordatorio_enviado,
            "puerta_desde": p.puerta_desde.isoformat() if p.puerta_desde else None,
        }

    def _video_item(self, v: Pieza) -> dict[str, Any]:
        detalle = v.detalle or {}
        return {
            "objeto_tipo": "video",
            "objeto_id": v.id,
            "titulo": "Video",
            "estado": v.estado,
            "resumen": detalle.get("modo", ""),
            "ruta": v.ruta,
            "tipo": "video",
            "duracion": detalle.get("duracion"),
            "recordatorio_enviado": v.recordatorio_enviado,
            "puerta_desde": v.puerta_desde.isoformat() if v.puerta_desde else None,
        }

    # ------------------------------------------------------------- decisiones
    def aprobar_lote(
        self,
        marca_id: int,
        puerta: int,
        items: list[dict[str, Any]],
        *,
        usuario: str = "cliente",
        idioma: str = "es",
    ) -> dict[str, Any]:
        """Aprobacion en lote (P09). Cada decision se guarda en `aprobacion`."""
        if puerta not in _PUERTA_OBJETOS:
            raise ValueError(f"Puerta invalida: {puerta}")

        aprobados = 0
        errores: list[str] = []
        for item in items:
            objeto_tipo = item.get("objeto_tipo", "")
            objeto_id = item.get("objeto_id")
            if objeto_tipo not in _PUERTA_OBJETOS[puerta]:
                errores.append(f"{objeto_tipo} no pertenece a la Puerta {puerta}.")
                continue
            ok = self._decidir(
                marca_id, puerta, objeto_tipo, objeto_id, "aprobado",
                nota=item.get("nota", ""), usuario=usuario, idioma=idioma,
            )
            if ok:
                aprobados += 1
            else:
                errores.append(f"No se encontro {objeto_tipo} {objeto_id}.")

        self.db.commit()
        return {
            "ok": len(errores) == 0,
            "aprobados": aprobados,
            "errores": errores,
            "resumen": t("lote_aprobado", idioma).format(n=aprobados, m=len(items), p=puerta),
        }

    def rechazar(
        self,
        marca_id: int,
        puerta: int,
        objeto_tipo: str,
        objeto_id: int,
        *,
        motivo: str = "",
        usuario: str = "cliente",
        idioma: str = "es",
    ) -> dict[str, Any]:
        """Un rechazo pide motivo opcional y alimenta `perfil_preferencias`."""
        if puerta not in _PUERTA_OBJETOS:
            raise ValueError(f"Puerta invalida: {puerta}")
        if objeto_tipo not in _PUERTA_OBJETOS[puerta]:
            raise ValueError(f"{objeto_tipo} no pertenece a la Puerta {puerta}.")

        ok = self._decidir(
            marca_id, puerta, objeto_tipo, objeto_id, "rechazado",
            nota=motivo, usuario=usuario, idioma=idioma,
        )
        if not ok:
            return {"ok": False, "error_legible": "No se encontro el objeto."}
        if motivo:
            self._alimentar_rechazos(marca_id, puerta, objeto_tipo, objeto_id, motivo)
        self.db.commit()
        return {
            "ok": True,
            "resumen": t("rechazo_motivo", idioma).format(motivo=motivo or "sin motivo"),
        }

    def _decidir(
        self,
        marca_id: int,
        puerta: int,
        objeto_tipo: str,
        objeto_id: int,
        decision: str,
        *,
        nota: str = "",
        usuario: str = "cliente",
        idioma: str = "es",
    ) -> bool:
        """Aplica la decision y deja el rastro en `aprobacion`."""
        obj = self._objeto(marca_id, objeto_tipo, objeto_id)
        if obj is None:
            return False

        if decision == "aprobado":
            self._aprobar(objeto_tipo, obj)
        else:
            self._rechazar(objeto_tipo, obj)

        self.db.add(
            Aprobacion(
                marca_id=marca_id,
                puerta=puerta,
                objeto_tipo=objeto_tipo,
                objeto_id=objeto_id,
                decision=decision,
                nota=nota,
                # P00 uso personal: un solo usuario local, sin login.
                usuario="local",
                # P12-8: que IA genero el objeto aprobado/rechazado.
                ia_participo=self._agente_de(objeto_tipo, obj),
            )
        )
        return True

    def _agente_de(self, objeto_tipo: str, obj: Any) -> str:
        """P12-8: nombre de la IA que participo en generar el objeto."""
        if objeto_tipo == "brief":
            return "explorador"
        if objeto_tipo == "publicacion":
            return "redactor"
        if objeto_tipo == "toma":
            return "productor"
        if objeto_tipo == "video":
            return "productor"
        if objeto_tipo == "pieza":
            # Reutilizador si nacio de una pieza padre; si no, productor.
            if getattr(obj, "pieza_padre_id", None):
                return "reutilizador"
            if getattr(obj, "tipo", "") == "video":
                return "productor"
            return "productor"
        return ""

    def _aprobar(self, objeto_tipo: str, obj: Any) -> None:
        if objeto_tipo in ("brief", "pieza", "publicacion", "video"):
            obj.estado = "aprobado"
            # Puerta 2: aprobar la secuencia aprueba todas sus tomas (P09),
            # para que el Productor pueda animarla sin tomas sueltas.
            if objeto_tipo == "pieza" and getattr(obj, "tipo", "") == "secuencia":
                for toma in self.db.query(Toma).filter(Toma.pieza_id == obj.id).all():
                    toma.estado = "aprobada"
            # Puerta 3: al aprobar el video se genera el export final en 1080p
            # (el borrador quedo en 720p para no cargar la CPU). Nunca rompe.
            if objeto_tipo == "video":
                from ..agentes.produccion import Produccion

                try:
                    Produccion(self.db).exportar_final(obj.marca_id, obj.id)
                except Exception:
                    pass
        elif objeto_tipo == "toma":
            obj.estado = "aprobada"

    def _rechazar(self, objeto_tipo: str, obj: Any) -> None:
        if objeto_tipo in ("brief", "pieza", "publicacion", "video"):
            obj.estado = "rechazado"
        elif objeto_tipo == "toma":
            obj.estado = "rechazada"

    def _objeto(self, marca_id: int, objeto_tipo: str, objeto_id: int) -> Any:
        modelo = {
            "brief": Brief,
            "pieza": Pieza,
            "toma": Toma,
            "publicacion": PublicacionTexto,
            "video": Pieza,
        }.get(objeto_tipo)
        if modelo is None:
            return None
        obj = self.db.get(modelo, objeto_id)
        if obj is None or getattr(obj, "marca_id", None) != marca_id:
            return None
        return obj

    def _alimentar_rechazos(
        self, marca_id: int, puerta: int, objeto_tipo: str, objeto_id: int, motivo: str
    ) -> None:
        pref = self.db.scalar(
            select(PerfilPreferencias).where(PerfilPreferencias.marca_id == marca_id)
        )
        if pref is None:
            pref = PerfilPreferencias(
                marca_id=marca_id, aprobados=[], rechazados=[], horarios=[], estilo=""
            )
            self.db.add(pref)
        rechazados = list(pref.rechazados or [])
        rechazados.append({
            "puerta": puerta,
            "objeto_tipo": objeto_tipo,
            "objeto_id": objeto_id,
            "motivo": motivo,
            "fecha": _ahora().isoformat(),
        })
        pref.rechazados = rechazados

    # ------------------------------------------------------- recordatorios
    def expirar_vencidos(self, marca_id: int, idioma: str = "es") -> int:
        """Sin respuesta a las `PUERTA_EXPIRA_HORAS`: pasa a `caducado`.

        Antes de caducar se envia UN recordatorio. Nunca se produce en silencio.
        """
        horas = self.config.settings.puerta_expira_horas
        ahora = _ahora()
        limite = ahora - timedelta(hours=horas)
        expirados = 0

        # Briefs en Puerta 1.
        for b in self.db.scalars(
            select(Brief).where(
                Brief.marca_id == marca_id, Brief.estado == "esperando_puerta_1"
            )
        ).all():
            if self._vencio(b, limite, ahora, marca_id, "1"):
                b.estado = "caducado"
                expirados += 1

        # Piezas en Puerta 2 (imagen/secuencia) y Puerta 3 (video).
        for p in self.db.scalars(
            select(Pieza).where(
                Pieza.marca_id == marca_id, Pieza.estado.in_(
                    ["esperando_puerta_2", "esperando_puerta_3"]
                )
            )
        ).all():
            puerta = "2" if p.estado == "esperando_puerta_2" else "3"
            if self._vencio(p, limite, ahora, marca_id, puerta):
                p.estado = "caducado"
                expirados += 1

        # Publicaciones en Puerta 3.
        for pub in self.db.scalars(
            select(PublicacionTexto).where(
                PublicacionTexto.marca_id == marca_id,
                PublicacionTexto.estado == "esperando_puerta_3",
            )
        ).all():
            if self._vencio(pub, limite, ahora, marca_id, "3"):
                pub.estado = "caducado"
                expirados += 1

        self.db.commit()
        return expirados

    def _vencio(
        self, obj: Any, limite: datetime, ahora: datetime, marca_id: int, puerta: str
    ) -> bool:
        """Envia el recordatorio si toca y decide si ya vencio."""
        desde = obj.puerta_desde
        if desde is None:
            # Recien llega a la puerta: arranca el reloj y no vence todavia.
            obj.puerta_desde = ahora
            return False
        # SQLite devuelve datetime naive aunque el campo sea tz-aware.
        if desde.tzinfo is None:
            desde = desde.replace(tzinfo=timezone.utc)

        # 1 recordatorio al llegar a la mitad del plazo (si aun no se envio).
        horas = self.config.settings.puerta_expira_horas
        mitad = desde + timedelta(hours=horas / 2)
        if not obj.recordatorio_enviado and ahora >= mitad:
            obj.recordatorio_enviado = True
            self.db.add(
                Historial(
                    marca_id=marca_id,
                    linea=t("recordatorio_puerta", "es").format(p=puerta),
                )
            )
        # Expira al cumplir el plazo completo sin decision.
        return desde <= limite

    def _asegurar_puerta_desde(self, obj: Any) -> None:
        """Si un objeto no tiene `puerta_desde`, lo marca (reloj de la puerta)."""
        if obj.puerta_desde is None:
            obj.puerta_desde = _ahora()
            self.db.flush()
