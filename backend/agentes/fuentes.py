"""Fuentes de senales para el Agente Explorador (P04).

Fuentes permitidas:
- Fase 1: YouTube Data API oficial (se integra con `YOUTUBE_API_KEY`; en P04
  queda como stub, no se inventan endpoints: P00-12).
- Fase 2 (asistida): el usuario pega enlaces o texto; el agente solo analiza
  lo pegado (`analizar_pegado`).
- Modo simulado: lee senales de ejemplo de `dataset/tendencias/`.
- PROHIBIDO: scraping automatico de paneles o redes. Aqui nunca ocurre.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import urlparse

from ..config import PROJECT_ROOT

_URL_RE = re.compile(r"https?://[^\s\"'<>]+")


@dataclass
class SenalDato:
    """Senal sin persistir, tal como llega de la fuente."""

    fuente: str
    titulo: str
    enlace: str = ""
    fecha: Optional[datetime] = None
    pais: str = ""
    idioma: str = ""
    categoria: str = ""
    palabras_clave: list[str] = field(default_factory=list)
    momentum: float = 0.5
    saturacion: float = 0.5
    vida_util_horas: float = 72.0
    factibilidad: float = 0.5
    relevancia: float = 0.5

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SenalDato":
        campos = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        fecha = campos.get("fecha")
        if isinstance(fecha, str) and fecha:
            try:
                campos["fecha"] = datetime.fromisoformat(fecha.replace("Z", "+00:00"))
            except ValueError:
                campos["fecha"] = None
        return cls(**campos)


def _normalizar(txt: str) -> str:
    return (txt or "").strip().lower()


def recolectar_simulado() -> list[SenalDato]:
    """Lee senales de ejemplo de `dataset/tendencias/` (modo simulado)."""
    carpeta = PROJECT_ROOT / "dataset" / "tendencias"
    if not carpeta.exists():
        return []
    senales: list[SenalDato] = []
    for archivo in sorted(carpeta.glob("*.json")):
        try:
            datos = json.loads(archivo.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(datos, dict):
            datos = [datos]
        for item in datos:
            if isinstance(item, dict):
                senales.append(SenalDato.from_dict(item))
    return senales


def recolectar(marca_id: int, config: Any) -> list[SenalDato]:
    """Elige la fuente segun el modo. En P04 solo simulado + Fase 2 asistida."""
    if config.modo_simulado:
        return recolectar_simulado()
    # Fase 1 (YouTube Data API) queda como stub TODO (P00-12).
    return []


def analizar_pegado(texto: str) -> list[SenalDato]:
    """Fase 2 asistida: solo analiza lo que el usuario pego (P04-10/11).

    Extrae enlaces y trata cada linea como una senal. Nunca sale a buscar
    por su cuenta.
    """
    senales: list[SenalDato] = []
    lineas = [ln.strip() for ln in (texto or "").splitlines() if ln.strip()]
    if not lineas and _URL_RE.search(texto or ""):
        lineas = [texto]

    for linea in lineas:
        enlaces = _URL_RE.findall(linea)
        if enlaces:
            url = enlaces[0]
            host = urlparse(url).netloc or "asistida"
            titulo = linea.replace(url, "").strip() or host
            senales.append(SenalDato(fuente=host, titulo=titulo, enlace=url))
        else:
            # Texto sin enlace: se guarda como senal sin enlace (se descartara
            # para briefs, pero el agente "analiza lo pegado").
            senales.append(SenalDato(fuente="asistida", titulo=linea, enlace=""))
    return senales
