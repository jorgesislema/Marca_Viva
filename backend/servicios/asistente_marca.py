"""Asistente de Marca (P15 asistente): chat que llena la marca en 8 pasos.

El asistente reune y PROPONE los datos; la boveda y sus reglas siguen siendo
las de P03. Una pregunta por turno, nunca dos. Nada que cueste dinero real
corre sin `aprobado_gasto`. En modo simulado usa `dataset/asistente_marca/`
(guion fijo) y `dataset/personajes/` (candidatos de ancla), costo 0.

Reglas P00: no inventar datos del negocio (faltantes quedan `[COMPLETAR]`),
no pedir datos personales ni claves, tono amable, guardar avance tras cada
respuesta (reanudable).
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT
from ..idiomas import t
from ..models import SesionAsistenteMarca

PASOS_TOTALES = 8
_GASTO_SIN_APROBAR = "GASTO_SIN_APROBAR"


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _guion() -> dict[str, Any]:
    ruta = PROJECT_ROOT / "dataset" / "asistente_marca" / "guion_ejemplo.json"
    if not ruta.exists():
        return {"pasos": []}
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return {"pasos": []}


def _paso_info(paso: int) -> dict[str, Any]:
    guion = _guion()
    for p in guion.get("pasos", []):
        if int(p.get("numero", 0)) == paso:
            return p
    return {}


def _boveda(marca_id: int) -> Path:
    import os

    raiz = Path(os.environ.get("MARCAVIVA_BOVEDA_ROOT") or (PROJECT_ROOT / "bovedas"))
    return raiz / str(marca_id)


def _salida(sesion: SesionAsistenteMarca) -> dict[str, Any]:
    return {
        "id": sesion.id,
        "paso": sesion.paso,
        "estado": sesion.estado,
        "idioma": sesion.idioma,
        "mensajes": sesion.mensajes or [],
        "borrador": sesion.borrador or {},
        "actualizada_en": sesion.actualizada_en.isoformat() if sesion.actualizada_en else None,
    }


# --------------------------------------------------------------- sesion
def crear_sesion(db: Any, idioma: str = "es") -> dict[str, Any]:
    """Crea la sesion y devuelve el primer mensaje del asistente."""
    sesion = SesionAsistenteMarca(
        paso=1,
        estado="en_curso",
        idioma=idioma,
        respuestas={},
        borrador={},
        mensajes=[],
        actualizada_en=_ahora(),
    )
    db.add(sesion)
    db.flush()
    inicio = t("asistente_inicio", idioma)
    sesion.mensajes = [{"rol": "asistente", "texto": inicio, "sugerido": False}]
    db.commit()
    db.refresh(sesion)
    return _salida(sesion)


def obtener_sesion(db: Any, sesion_id: int) -> Optional[dict[str, Any]]:
    sesion = db.get(SesionAsistenteMarca, sesion_id)
    if sesion is None:
        return None
    return _salida(sesion)


# --------------------------------------------------------------- mensaje
def _resumen_respuesta(paso: int, texto: str) -> str:
    """Una linea con lo que se entendio de la respuesta."""
    texto = (texto or "").strip()
    return texto[:120] if texto else "tu eleccion"


def _actualizar_borrador(sesion: SesionAsistenteMarca, paso: int, texto: str, sugerido: bool) -> str:
    """Guarda la respuesta en el borrador. Devuelve el resumen entendido."""
    borrador = dict(sesion.borrador or {})
    respuestas = dict(sesion.respuestas or {})
    info = _paso_info(paso)
    claves = info.get("claves", [])
    resumen = _resumen_respuesta(paso, texto)

    # Marca de procedencia: "dicho por ti" o "sugerido".
    for clave in claves:
        if clave == "nombre":
            borrador["nombre"] = (texto.split(",")[0].strip() or "Marca sin nombre")[:120]
        elif clave == "rubro":
            borrador["rubro"] = texto[:200]
        elif clave == "descripcion":
            borrador["descripcion"] = texto[:400]
        elif clave == "publico_objetivo":
            borrador["publico_objetivo"] = texto[:200]
        elif clave == "tono_texto":
            borrador["tono_texto"] = texto[:120]
        elif clave == "paleta":
            # Si el usuario aprueba, se usa la paleta propuesta; si no, otra.
            propuesta = info.get("paleta") or {}
            borrador["paleta"] = propuesta if texto.lower().strip() in ("si", "ok", "aprobar") else {
                "primario": "#8B5E3C", "secundario": "#4A7C59", "acento": "#E8C547",
            }
        elif clave == "temas_prohibidos":
            partes = [p.strip().lower() for p in texto.split(",") if p.strip()]
            borrador["temas_prohibidos"] = partes
        elif clave == "palabras_vetadas":
            partes = [p.strip().lower() for p in texto.split(",") if p.strip()]
            borrador["palabras_vetadas"] = partes
        elif clave == "rasgos_invariables":
            partes = [p.strip().lower() for p in texto.split(",") if p.strip()]
            borrador["rasgos_invariables"] = {p: 1.0 for p in partes} or {"expresion": 1.0}
        elif clave == "prohibiciones":
            borrador["prohibiciones"] = [p.strip().lower() for p in texto.split(",") if p.strip()]
        elif clave == "ideas_imagen":
            borrador["ideas_imagen"] = texto[:300]
        elif clave == "voz":
            borrador["voz"] = texto[:60]
        elif clave == "plataformas":
            partes = [p.strip().lower() for p in texto.split(",") if p.strip()]
            borrador["plataformas"] = partes or ["instagram"]

    # Si el paso 1 fue "no se" o vago, la sugerencia ya trae el negocio.
    if paso == 1 and "nombre" not in borrador:
        borrador["nombre"] = "Marca sin nombre"

    respuestas[str(paso)] = {"texto": texto, "sugerido": sugerido, "resumen": resumen}
    sesion.respuestas = respuestas
    sesion.borrador = borrador
    return resumen


def _pregunta_siguiente(paso: int, idioma: str) -> str:
    """Texto de la pregunta del paso dado (UNA sola, nunca dos)."""
    info = _paso_info(paso)
    if not info:
        return t("asistente_listo", idioma)
    pregunta = info.get("pregunta", "")
    opciones = info.get("opciones") or []
    if opciones:
        return f"{pregunta} Opciones: {', '.join(opciones)}."
    return pregunta


def _sugerencia_del_paso(paso: int) -> str:
    return str(_paso_info(paso).get("sugerencia", ""))


def procesar_mensaje(
    db: Any,
    sesion_id: int,
    *,
    texto: str = "",
    accion: str = "",
    idioma: str = "es",
) -> dict[str, Any]:
    """Procesa lo que dijo la persona y devuelve la respuesta del asistente."""
    sesion = db.get(SesionAsistenteMarca, sesion_id)
    if sesion is None:
        raise ValueError("Sesion no encontrada.")
    if sesion.estado == "completa":
        raise ValueError("La sesion ya esta completa.")

    paso = sesion.paso
    mensajes = list(sesion.mensajes or [])
    sugerido = False

    # Guardar lo que dijo la persona (si no es una accion de control).
    if accion not in ("aprobar", "no_se", "editar"):
        if texto.strip():
            mensajes.append({"rol": "usuario", "texto": texto.strip(), "sugerido": False})

    # 1) "No se": proponer la sugerencia del paso (marcada "sugerido").
    if accion == "no_se" or not texto.strip():
        propuesta = _sugerencia_del_paso(paso) or "Sugerencia de ejemplo"
        resumen = _actualizar_borrador(sesion, paso, propuesta, True)
        sugerido = True
        mensajes.append({"rol": "usuario", "texto": propuesta, "sugerido": True})
    else:
        resumen = _actualizar_borrador(sesion, paso, texto, False)

    # 2) Respuesta del asistente: resumen + pregunta del siguiente paso.
    respuesta_asistente = [t("asistente_entiendi", idioma).format(resumen=resumen)]
    if paso < PASOS_TOTALES:
        siguiente = paso + 1
        respuesta_asistente.append(_pregunta_siguiente(siguiente, idioma))
        sesion.paso = siguiente
        sesion.estado = "en_curso"
    else:
        sesion.paso = PASOS_TOTALES
        sesion.estado = "completa"
        respuesta_asistente.append(t("asistente_listo", idioma))

    mensajes.append({"rol": "asistente", "texto": " ".join(respuesta_asistente), "sugerido": False})
    sesion.mensajes = mensajes
    sesion.actualizada_en = _ahora()
    db.commit()
    db.refresh(sesion)
    return _salida(sesion)


# --------------------------------------------------------------- personaje
def generar_candidatos(db: Any, sesion_id: int, aprobado_gasto: bool, idioma: str = "es") -> dict[str, Any]:
    """Genera hasta 3 candidatos de ancla (P15 paso 6).

    Sin `aprobado_gasto` devuelve `GASTO_SIN_APROBAR`. En simulado copia
    `dataset/personajes/01-03.png` (costo 0).
    """
    sesion = db.get(SesionAsistenteMarca, sesion_id)
    if sesion is None:
        raise ValueError("Sesion no encontrada.")
    if not aprobado_gasto:
        return {"ok": False, "clave": _GASTO_SIN_APROBAR,
                "error_legible": t("asistente_costo", idioma)}

    # Simulado: copia 3 personajes de ejemplo a la boveda de la sesion.
    origen = PROJECT_ROOT / "dataset" / "personajes"
    candidatos: list[str] = []
    # Se usa un id de marca provisional (0) para no tocar una marca real.
    destino = _boveda(0) / "asistente" / f"sesion_{sesion_id}"
    destino.mkdir(parents=True, exist_ok=True)
    for i, archivo in enumerate(sorted(origen.glob("*.png"))[:3], 1):
        copia = destino / f"candidato_{i}.png"
        shutil.copy2(archivo, copia)
        candidatos.append(str(copia))

    borrador = dict(sesion.borrador or {})
    borrador["candidatos"] = candidatos
    sesion.borrador = borrador
    sesion.actualizada_en = _ahora()
    db.commit()
    return {"ok": True, "candidatos": candidatos, "costo": 0.0}


def elegir_candidato(db: Any, sesion_id: int, ruta: str) -> dict[str, Any]:
    """La persona elige UN candidato como ancla (inmutable despues, P03)."""
    sesion = db.get(SesionAsistenteMarca, sesion_id)
    if sesion is None:
        raise ValueError("Sesion no encontrada.")
    borrador = dict(sesion.borrador or {})
    candidatos = borrador.get("candidatos") or []
    if ruta not in candidatos:
        raise ValueError("Candidato no valido.")
    borrador["ancla_ruta"] = ruta
    sesion.borrador = borrador
    sesion.actualizada_en = _ahora()
    db.commit()
    return _salida(sesion)


# --------------------------------------------------------------- crear marca
def _base64_de_archivo(ruta: str) -> bytes:
    """Devuelve el archivo como BYTES (no base64): crear_marca_completa
    espera el contenido ya decodificado (P03)."""
    p = Path(ruta)
    if not p.exists():
        return b""
    try:
        return p.read_bytes()
    except Exception:
        return b""


def crear_marca(db: Any, sesion_id: int, idioma: str = "es") -> dict[str, Any]:
    """Crea la marca con los datos reunidos (reutiliza P03). Devuelve marca_id."""
    from .marca_completa import crear_marca_completa

    sesion = db.get(SesionAsistenteMarca, sesion_id)
    if sesion is None:
        raise ValueError("Sesion no encontrada.")
    if sesion.estado != "completa":
        raise ValueError("El asistente todavia no termino los 8 pasos.")

    borrador = dict(sesion.borrador or {})
    ancla_ruta = str(borrador.get("ancla_ruta", "") or "")
    if not ancla_ruta:
        raise ValueError("Falta elegir el ancla del personaje.")

    nombre = str(borrador.get("nombre", "") or "").strip() or "Marca sin nombre"
    resultado = crear_marca_completa(
        db,
        nombre=nombre,
        idioma=sesion.idioma or idioma,
        tono_texto=str(borrador.get("tono_texto", "") or ""),
        temas_prohibidos=list(borrador.get("temas_prohibidos") or []),
        palabras_vetadas=list(borrador.get("palabras_vetadas") or []),
        paleta=dict(borrador.get("paleta") or {}),
        logo_bytes=None,
        logo_nombre="",
        ancla_bytes=_base64_de_archivo(ancla_ruta),
        ancla_nombre="ancla.png",
        es_persona_real=False,
        tiene_permiso_escrito=False,
        rasgos_invariables=dict(borrador.get("rasgos_invariables") or {}),
        prohibiciones=list(borrador.get("prohibiciones") or []),
        nombre_personaje=str(borrador.get("nombre", "") or "Personaje"),
        voz=str(borrador.get("voz", "") or ""),
        plataformas=list(borrador.get("plataformas") or []),
    )
    marca_id = int(resultado["marca_id"])
    sesion.marca_id = marca_id
    sesion.estado = "completa"
    sesion.actualizada_en = _ahora()
    mensajes = list(sesion.mensajes or [])
    mensajes.append({"rol": "asistente", "texto": t("asistente_listo", idioma), "sugerido": False})
    sesion.mensajes = mensajes
    db.commit()
    return {"ok": True, "marca_id": marca_id, "ficha_personaje": resultado.get("ficha_personaje")}
