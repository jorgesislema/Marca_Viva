"""Agente Explorador de Tendencias (P04).

Cada dia busca ideas que encajan con la marca, las puntua y las propone a la
Puerta 1. NUNCA produce solo (P04-6, P00-4). Flujo: recolectar -> guardar en
`senal` -> filtrar (duplicados, idioma/pais, temas prohibidos, descarte duro)
-> puntuar (pesos) -> tomar 3-5 mejores -> brief con IA (con fuente/fecha/
enlace obligatorios) -> resumen diario a la Puerta 1.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adaptadores.cadena import get_cadena
from ..config import get_config
from ..idiomas import t
from ..models import Brief, Marca, PerfilPreferencias, Senal
from .fuentes import SenalDato, analizar_pegado, recolectar

# Pesos del puntaje (P04-4). Suma 100.
PESOS = {
    "relevancia": 30,
    "momentum": 25,
    "frescura": 20,
    "poca_saturacion": 15,
    "factibilidad": 10,
}

# Descarte duro: politica, tragedias, controversia (P04-3).
DESCARTE_DURO = (
    "politica", "politico", "politicos", "politicas", "elecciones",
    "tragedia", "tragico", "tragica", "controversia", "escandalo",
    "noticia roja", "violencia", "accidente", "muerto", "muerta", "muertos", "guerra",
)


def _aparece(texto: str, termino: str) -> bool:
    """Coincidencia robusta: busca el termino y su raiz sin vocal final.

    "politica" -> "politic", asi tambien captura "politico"/"politicos".
    """
    t = (termino or "").lower().strip()
    if not t:
        return False
    if t in texto:
        return True
    if len(t) > 3 and t[-1] in "aeos":
        return t[:-1] in texto
    return False


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class ResultadoExploracion:
    briefs: list[Brief] = field(default_factory=list)
    total_senales: int = 0
    descartadas: int = 0
    resumen: str = ""
    clave: str = ""  # ideas_encontradas | sin_ideas


class ExploradorTendencias:
    def __init__(self, db: Session, config: Any = None):
        self.db = db
        self.config = config or get_config()

    # ------------------------------------------------------------------ API
    def explorar(
        self,
        marca_id: int,
        *,
        pais: str = "",
        top: int = 5,
        idioma: str = "es",
    ) -> ResultadoExploracion:
        marca = self.db.get(Marca, marca_id)
        if marca is None:
            raise ValueError("Marca no encontrada")

        senales = recolectar(marca_id, self.config)
        return self._procesar(marca, senales, pais=pais, top=top, idioma=idioma)

    def explorar_asistida(
        self,
        marca_id: int,
        *,
        texto: str,
        pais: str = "",
        top: int = 5,
        idioma: str = "es",
    ) -> ResultadoExploracion:
        marca = self.db.get(Marca, marca_id)
        if marca is None:
            raise ValueError("Marca no encontrada")
        # Solo lo pegado por el usuario (P04-11). Sin scraping.
        return self._procesar(marca, analizar_pegado(texto), pais=pais, top=top, idioma=idioma)

    # --------------------------------------------------------------- flujo
    def _procesar(
        self,
        marca: Marca,
        senales: list[SenalDato],
        *,
        pais: str,
        top: int,
        idioma: str,
    ) -> ResultadoExploracion:
        ahora = _ahora()
        validas, descartadas = self._guardar_validas(marca, senales, pais, ahora)

        puntuadas = [(s, fila, self._puntuar(s, ahora)) for s, fila in validas]
        puntuadas.sort(key=lambda x: x[2][0], reverse=True)

        # Tomar 3 a 5 mejores (P04-5); si hay menos, se toma lo que haya.
        cuantos = min(top, len(puntuadas))
        seleccion = puntuadas[:cuantos]

        briefs: list[Brief] = []
        for senal, fila, (puntaje, factores) in seleccion:
            brief = self._crear_brief(marca, senal, fila, puntaje, factores, ahora, idioma)
            if brief is not None:
                briefs.append(brief)

        if briefs:
            self.db.commit()
            resumen = t("ideas_encontradas", idioma).format(n=len(briefs))
            clave = "ideas_encontradas"
        else:
            self.db.commit()
            resumen = t("sin_ideas", idioma)
            clave = "sin_ideas"

        return ResultadoExploracion(
            briefs=briefs,
            total_senales=len(validas),
            descartadas=descartadas,
            resumen=resumen,
            clave=clave,
        )

    def _guardar_validas(
        self,
        marca: Marca,
        senales: list[SenalDato],
        pais: str,
        ahora: datetime,
    ) -> tuple[list[tuple[SenalDato, Senal]], int]:
        """Filtra (duplicados, idioma/pais, prohibidos, duro) y persiste."""
        validas: list[tuple[SenalDato, Senal]] = []
        descartadas = 0
        vistos: set[str] = set()

        for senal in senales:
            # Brief sin enlace nunca aparece (P04-6 y criterio de listo).
            if not senal.enlace:
                descartadas += 1
                continue

            clave_enlace = senal.enlace.strip()
            # Duplicado en esta corrida.
            if clave_enlace in vistos:
                descartadas += 1
                continue
            # Duplicado ya guardado en la base (corridas anteriores).
            existe = self.db.scalar(
                select(Senal).where(
                    Senal.marca_id == marca.id,
                    Senal.enlace == clave_enlace,
                )
            )
            if existe is not None:
                descartadas += 1
                continue

            if not self._pasa_filtros(marca, senal, pais):
                descartadas += 1
                continue

            fila = Senal(
                marca_id=marca.id,
                fuente=senal.fuente,
                titulo=senal.titulo,
                enlace=clave_enlace,
                fecha=senal.fecha or ahora,
            )
            self.db.add(fila)
            self.db.flush()
            vistos.add(clave_enlace)
            validas.append((senal, fila))

        self.db.commit()
        return validas, descartadas

    def _pasa_filtros(self, marca: Marca, senal: SenalDato, pais: str) -> bool:
        # Otro idioma.
        if senal.idioma and marca.idioma and senal.idioma != marca.idioma:
            return False
        # Otro pais (si la senal lo declara).
        if pais and senal.pais and senal.pais != pais:
            return False

        texto = " ".join(
            [senal.titulo, senal.categoria, " ".join(senal.palabras_clave)]
        ).lower()

        # Descarte duro.
        if any(_aparece(texto, k) for k in DESCARTE_DURO):
            return False
        # Temas prohibidos de la marca.
        for tema in marca.temas_prohibidos or []:
            if _aparece(texto, str(tema)):
                return False
        return True

    # ------------------------------------------------------------- puntaje
    def _frescura(self, senal: SenalDato, ahora: datetime) -> float:
        if senal.fecha is None:
            return 0.5
        horas = (ahora - senal.fecha).total_seconds() / 3600.0
        vida = max(1.0, senal.vida_util_horas)
        return max(0.0, min(1.0, 1.0 - horas / vida))

    def _puntuar(
        self, senal: SenalDato, ahora: datetime
    ) -> tuple[float, dict[str, float]]:
        factores = {
            "relevancia": max(0.0, min(1.0, senal.relevancia)),
            "momentum": max(0.0, min(1.0, senal.momentum)),
            "frescura": round(self._frescura(senal, ahora), 2),
            "poca_saturacion": round(1.0 - max(0.0, min(1.0, senal.saturacion)), 2),
            "factibilidad": max(0.0, min(1.0, senal.factibilidad)),
        }
        total = sum(PESOS[k] * v for k, v in factores.items())
        return round(total, 1), factores

    # ------------------------------------------------------------- brief
    def _crear_brief(
        self,
        marca: Marca,
        senal: SenalDato,
        fila: Senal,
        puntaje: float,
        factores: dict[str, float],
        ahora: datetime,
        idioma: str,
    ) -> Optional[Brief]:
        # Cada brief DEBE llevar fuente, fecha y enlace de su senal (P04-6).
        if not (fila.fuente and fila.enlace and fila.fecha):
            return None

        # Pedir a la IA de texto (simulado en P04) el guion del brief.
        cadena = get_cadena("texto")
        resultado = cadena.ejecutar(
            instrucciones=f"Genera un brief corto para la tendencia: {senal.titulo}",
            contexto={"marca": marca.nombre, "tono": marca.tono_texto},
            idioma=idioma,
        )
        guion = (
            resultado.datos.get("texto", "") if resultado.ok else ""
        ) or f"[SIMULADO] Guion sobre {senal.titulo} para {marca.nombre}."

        idea = senal.titulo
        porque = f"Encaja con {marca.nombre} y su tono: {marca.tono_texto or 'natural'}."
        caduca = ahora + timedelta(hours=self.config.settings.tendencias_vida_horas)

        brief = Brief(
            marca_id=marca.id,
            senal_id=fila.id,
            titulo=senal.titulo,
            guion=guion,
            estado="esperando_puerta_1",
            caduca_en=caduca,
            detalle={
                "idea": idea,
                "porque_encaja": porque,
                "puntaje": puntaje,
                "factores": factores,
                "fuente": fila.fuente,
                "enlace": fila.enlace,
                "fecha": fila.fecha.isoformat(),
            },
        )
        self.db.add(brief)
        fila.puntaje = puntaje
        self.db.flush()
        return brief

    # ------------------------------------------------------- puerta 1 / expiracion
    def expirar_vencidos(self, marca_id: int) -> int:
        """Briefs pasados de `caduca_en` pasan a `caducado` (P04-7)."""
        ahora = _ahora()
        vencidos = self.db.scalars(
            select(Brief).where(
                Brief.marca_id == marca_id,
                Brief.estado == "esperando_puerta_1",
                Brief.caduca_en < ahora,
            )
        ).all()
        for brief in vencidos:
            brief.estado = "caducado"
        self.db.commit()
        return len(vencidos)

    def rechazar_brief(self, marca_id: int, brief_id: int, motivo: str = "") -> bool:
        """Guarda el motivo en `perfil_preferencias` (P04-9)."""
        brief = self.db.get(Brief, brief_id)
        if brief is None or brief.marca_id != marca_id:
            return False
        brief.estado = "rechazado"
        if motivo:
            pref = self.db.scalar(
                select(PerfilPreferencias).where(PerfilPreferencias.marca_id == marca_id)
            )
            if pref is None:
                pref = PerfilPreferencias(marca_id=marca_id, aprobados=[], rechazados=[], horarios=[], estilo="")
                self.db.add(pref)
            rechazados = list(pref.rechazados or [])
            rechazados.append({"brief_id": brief_id, "motivo": motivo})
            pref.rechazados = rechazados
        self.db.commit()
        return True
