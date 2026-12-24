"""Gobernador de gasto (P02).

Nunca se sobregira. Antes de cada paso de pago:
1. Se calcula el costo estimado.
2. Se revisan `PRESUPUESTO_DIARIO_USD` y, para video, `VIDEO_CREDITOS_MAX`.
3. Si no alcanza: el paso se bloquea (el trabajo pasa a `escalado`) con el
   mensaje fijo. Nunca sobregirar.
4. Si el paso es de pago real: exige `aprobado_para_gasto`.
5. Cada gasto se guarda en `consumo` (lo hace `servicios.pasos`).

En modo simulado el costo es 0, asi que nunca se exige aprobacion y nunca se
supera el presupuesto (P00-5). Los creditos de video son un tope duro (P00-7).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import ConfigContext, get_config
from .idiomas import t
from .models import Consumo


@dataclass
class Autorizacion:
    """Resultado de evaluar un paso antes de gastar."""

    permitido: bool
    clave: str = ""       # clave i18n del motivo de bloqueo
    motivo: str = ""      # mensaje legible (ya traducido)
    costo: float = 0.0    # costo estimado que se autoriza


class Gobernador:
    def __init__(self, db: Session, config: ConfigContext | None = None):
        self.db = db
        self.config = config or get_config()

    # ------------------------------------------------------------- consultas
    def creditos_usados(self, marca_id: int | None = None) -> float:
        """Creditos consumidos (suma de `cantidad`).

        `marca_id=None` suma TODAS las marcas (tope global). Con marca_id
        suma solo esa marca. Los trabajos en cola registran cantidad=0, asi
        que solo cuentan los pasos que realmente corrieron.
        """
        consulta = select(func.coalesce(func.sum(Consumo.cantidad), 0.0))
        if marca_id is not None:
            consulta = consulta.where(Consumo.marca_id == marca_id)
        return float(self.db.scalar(consulta) or 0.0)

    def creditos_restantes(self, marca_id: int | None = None) -> float:
        """Creditos que quedan hasta el tope duro (nunca negativo)."""
        return max(0.0, self.config.settings.creditos_max_totales - self.creditos_usados(marca_id))

    def video_restantes(self, marca_id: int) -> int:
        """Creditos de video que quedan (tope duro)."""
        usados = (
            self.db.scalar(
                select(func.count())
                .select_from(Consumo)
                .where(Consumo.marca_id == marca_id, Consumo.unidad == "video")
            )
            or 0
        )
        return max(0, self.config.settings.video_creditos_max - usados)

    def gasto_hoy(self, marca_id: int) -> float:
        """Suma de costos reales de la marca desde el inicio del dia local."""
        cfg = self.config.settings
        try:
            zona = ZoneInfo(cfg.zona_horaria)
        except Exception:
            zona = timezone.utc
        ahora_local = datetime.now(zona)
        inicio_local = ahora_local.replace(hour=0, minute=0, second=0, microsecond=0)
        inicio_utc = inicio_local.astimezone(timezone.utc)

        total = (
            self.db.scalar(
                select(func.coalesce(func.sum(Consumo.costo), 0.0)).where(
                    Consumo.marca_id == marca_id,
                    Consumo.fecha >= inicio_utc,
                )
            )
            or 0.0
        )
        return float(total)

    # ------------------------------------------------------------- decision
    def autorizar(
        self,
        marca_id: int,
        tipo: str,
        costo_estimado: float,
        aprobado_para_gasto: bool = False,
        idioma: str = "es",
        cantidad: float = 1.0,
    ) -> Autorizacion:
        """Decide si un paso puede correr. Nunca permite sobregirar."""
        cfg = self.config.settings

        # 0. Tope duro de creditos totales (P16). Nunca se pasa: si este paso
        # haria superar CREDITOS_MAX_TOTALES, se bloquea ANTES de gastar.
        if cantidad > 0 and self.creditos_usados() + cantidad > cfg.creditos_max_totales:
            return Autorizacion(False, "creditos_agotados", t("creditos_agotados", idioma))

        # 1. Tope duro de video.
        if tipo == "video" and self.video_restantes(marca_id) <= 0:
            return Autorizacion(False, "video_agotado", t("video_agotado", idioma))

        # 2. Paso de pago real sin aprobacion humana.
        if costo_estimado > 0 and not aprobado_para_gasto:
            return Autorizacion(False, "necesita_aprobacion", t("necesita_aprobacion", idioma))

        # 3. Presupuesto diario.
        if self.gasto_hoy(marca_id) + costo_estimado > cfg.presupuesto_diario_usd:
            return Autorizacion(False, "tope_gasto", t("tope_gasto", idioma))

        return Autorizacion(True, costo=costo_estimado)
