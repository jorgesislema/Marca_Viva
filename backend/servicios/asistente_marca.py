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

from ..config import PROJECT_ROOT, get_config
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


def _actualizar_borrador(sesion: SesionAsistenteMarca, paso: int, texto: str, sugerido: bool, paleta_propuesta: dict[str, Any] | None = None) -> str:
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
            propuesta = paleta_propuesta if isinstance(paleta_propuesta, dict) and paleta_propuesta.get("primario") else (info.get("paleta") or {})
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


# ------------------------------------------------------------------ IA (P20 T3)
# Con MODO_SIMULADO=true las propuestas salen de PLANTILLAS POR RUBRO segun lo
# que el usuario conto (nunca del negocio fijo de ejemplo). Con modo real se
# llama al adaptador de texto configurado (LLM_*) solo si la persona aprobo el
# gasto; si el proveedor aun es stub o falla, se cae a las mismas plantillas
# (el programa nunca se rompe). Devuelve (texto, paleta|None, ia_modo).
_RUBROS: dict[str, dict[str, Any]] = {
    "comida": {
        "palabras": ["empanada", "comida", "restaurante", "cafeteria", "cafe", "panaderia", "pizza", "cocina"],
        "publico": "Vecinos y clientes que buscan comida rica y cerca de casa o del trabajo",
        "tono": "Cercano y directo, con humor sutil",
        "paleta": {"primario": "#D9552C", "secundario": "#3E7C4F", "acento": "#F2B705"},
        "temas": "politica, precios inventados, promesas de salud",
        "personaje": "Un cocinero amable con sombrero alto y su cuchara de madera estrella",
        "voz": "voz_a",
        "plataformas": "instagram, tiktok",
    },
    "ropa": {
        "palabras": ["ropa", "moda", "zapato", "prenda", "vestido", "tela", "tienda de ropa"],
        "publico": "Personas que compran ropa en linea y siguen tendencias",
        "tono": "Divertido y joven, con energia",
        "paleta": {"primario": "#7C5CFF", "secundario": "#FF6B9D", "acento": "#FFC53D"},
        "temas": "politica, tallas inventadas, descuentos falsos",
        "personaje": "Una prenda estrella con ojos amigables y gorra a la moda",
        "voz": "voz_b",
        "plataformas": "instagram, tiktok",
    },
    "belleza": {
        "palabras": ["belleza", "salon", "peluqueria", "maquillaje", "unas", "barberia"],
        "publico": "Clientes que buscan verse bien y probar productos nuevos",
        "tono": "Elegante y sobrio, sin tecnicismos",
        "paleta": {"primario": "#E85D9E", "secundario": "#C9A227", "acento": "#F6E7C1"},
        "temas": "politica, promesas de salud, resultados garantizados",
        "personaje": "Una artista de la belleza con su brocha y espejo estrella",
        "voz": "voz_c",
        "plataformas": "instagram, tiktok",
    },
    "tienda": {
        "palabras": ["tienda", "ventas", "productos", "almacen", "local", "comercio"],
        "publico": "Clientes del barrio y compradores en linea de productos variados",
        "tono": "Cercano y directo, con humor sutil",
        "paleta": {"primario": "#2563EB", "secundario": "#14B8A6", "acento": "#F97316"},
        "temas": "politica, precios inventados",
        "personaje": "Una caja feliz de compras con brazos amables y su producto estrella",
        "voz": "voz_a",
        "plataformas": "instagram, facebook",
    },
    "servicios": {
        "palabras": ["servicio", "reparacion", "clases", "asesoria", "mantenimiento", "tecnico"],
        "publico": "Personas y negocios que necesitan resolver un problema rapido",
        "tono": "Elegante y sobrio, sin tecnicismos",
        "paleta": {"primario": "#0EA5E9", "secundario": "#64748B", "acento": "#22C55E"},
        "temas": "politica, garantias inventadas",
        "personaje": "Un ayudante amable con su herramienta estrella en la mano",
        "voz": "voz_b",
        "plataformas": "facebook, instagram",
    },
    "otro": {
        "palabras": [],
        "publico": "Tus clientes ideales: empieza por quienes ya te conocen y confian en ti",
        "tono": "Cercano y directo, con humor sutil",
        "paleta": {"primario": "#8B5E3C", "secundario": "#4A7C59", "acento": "#E8C547"},
        "temas": "politica, religion, promesas sin sustento",
        "personaje": "Un personaje amable que representa tu producto o servicio estrella (describelo con tus palabras)",
        "voz": "voz_a",
        "plataformas": "instagram",
    },
}


def _rubro_desde(borrador: dict[str, Any]) -> str:
    texto = " ".join(
        str(borrador.get(k) or "") for k in ("negocio", "rubro", "descripcion", "nombre")
    ).lower()
    for rubro, datos in _RUBROS.items():
        if rubro != "otro" and any(p in texto for p in datos["palabras"]):
            return rubro
    return "otro"


def _propuesta_plantilla(paso: int, borrador: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
    """Propuesta por rubro para el paso (simulado). Nunca un negocio fijo."""
    t = _RUBROS[_rubro_desde(borrador)]
    if paso == 1:
        return "Un negocio por definir: en el siguiente paso me cuentas que vendes y a quien", None
    if paso == 2:
        return t["publico"], None
    if paso == 3:
        return t["tono"], None
    if paso == 4:
        return "si", dict(t["paleta"])
    if paso == 5:
        return t["temas"], None
    if paso == 6:
        return t["personaje"], None
    if paso == 7:
        return t["voz"], None
    if paso == 8:
        return t["plataformas"], None
    return "Una propuesta para tu negocio: revisala en el borrador y cambiala si quieres.", None


def _propuesta_ia(
    paso: int, sesion: SesionAsistenteMarca, idioma: str
) -> tuple[str, dict[str, Any] | None, str]:
    """IA del asistente: real si hay proveedor (con gasto aprobado aguas
    arriba), plantillas por rubro en simulado o si el real falla/stub."""
    borrador = dict(sesion.borrador or {})
    if not get_config().modo_simulado:
        try:
            from ..adaptadores.cadena import get_cadena

            campos = ", ".join(_paso_info(paso).get("claves", []))
            prompt = (
                f"Eres el asistente de una marca. Paso {paso} ({campos}). "
                f"Negocio contado: {borrador.get('rubro') or borrador.get('descripcion') or borrador.get('negocio') or ''}. "
                f"Borrador actual: {json.dumps(borrador, ensure_ascii=False)[:800]}. "
                "Responde SOLO con una propuesta breve y humana para este paso."
            )
            if paso == 4:
                prompt += ' Si es de colores responde SOLO un JSON {"primario":"#...","secundario":"#...","acento":"#..."}.'
            r = get_cadena("texto").ejecutar(instrucciones=prompt, idioma=idioma)
            if r.ok and (r.datos.get("texto") or "").strip():
                salida = r.datos["texto"].strip()
                if paso == 4:
                    limpio = salida.strip().strip("`").replace("json", "", 1).strip()
                    try:
                        paleta = json.loads(limpio)
                        if isinstance(paleta, dict) and paleta.get("primario"):
                            return "si", paleta, "real"
                    except Exception:
                        pass
                else:
                    return salida[:400], None, "real"
        except Exception:
            pass
        texto, paleta = _propuesta_plantilla(paso, borrador)
        return texto, paleta, "plantillas"
    texto, paleta = _propuesta_plantilla(paso, borrador)
    return texto, paleta, "simulado"


def procesar_mensaje(
    db: Any,
    sesion_id: int,
    *,
    texto: str = "",
    accion: str = "",
    idioma: str = "es",
    aprobado_gasto: bool = False,
) -> dict[str, Any]:
    """Procesa lo que dijo la persona y devuelve la respuesta del asistente."""
    sesion = db.get(SesionAsistenteMarca, sesion_id)
    if sesion is None:
        raise ValueError("Sesion no encontrada.")
    if sesion.estado == "completa":
        raise ValueError("La sesion ya esta completa.")

    modo_ia = "simulado" if get_config().modo_simulado else "real"
    quiere_ia = accion == "no_se" or not (texto or "").strip()
    # P20 T3: en modo real la IA solo corre con gasto aprobado por la persona.
    if modo_ia == "real" and quiere_ia and not aprobado_gasto:
        salida = _salida(sesion)
        salida["requiere_aprobacion"] = True
        salida["clave"] = _GASTO_SIN_APROBAR
        salida["ia_modo"] = "real"
        return salida

    paso = sesion.paso
    mensajes = list(sesion.mensajes or [])
    sugerido = False

    # Guardar lo que dijo la persona (si no es una accion de control).
    if accion not in ("aprobar", "no_se", "editar"):
        if texto.strip():
            mensajes.append({"rol": "usuario", "texto": texto.strip(), "sugerido": False})

    # 1) "No se": propuesta del cerebro IA (real o plantillas por rubro).
    if accion == "no_se" or not texto.strip():
        propuesta, paleta_prop, modo_ia = _propuesta_ia(paso, sesion, idioma)
        resumen = _actualizar_borrador(sesion, paso, propuesta, True, paleta_propuesta=paleta_prop)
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
    salida = _salida(sesion)
    salida["ia_modo"] = modo_ia
    return salida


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
