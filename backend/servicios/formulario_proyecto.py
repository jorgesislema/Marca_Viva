"""Formulario "Nuevo proyecto" (P22): validar, borrador, ayuda del agente
y creacion completa (carpeta + brief + escenas/lista) en un solo paso.

Reemplaza el asistente de 6 pantallas (P18) y la entrevista del Paso 1 de la
Guia (P19): al crear, la Guia abre en el Paso 2 (Plan) con todo ya lleno.
Sin gasto real salvo el escritor de escenas, que pide aprobacion (P21 T3).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT, get_config
from ..models import Ajuste, ListaFila, ListaPrompts, Marca, Proyecto
from . import guia as guia_svc
from .proyectos import (
    CLAVE_AJUSTE_CARPETA,
    guardar_referencias,
    obtener_carpeta_base,
)

TIPOS_FORM = ("video", "secuencia_animacion", "set_publicitario")
PLATAFORMAS_FORM = ("youtube", "shorts", "tiktok", "reels", "instagram_post", "facebook")
FORMATO_POR_PLATAFORMA = {
    "youtube": "16:9", "shorts": "9:16", "tiktok": "9:16",
    "reels": "9:16", "instagram_post": "1:1", "facebook": "1:1",
}
TEXTO_MODOS = ("ia", "guion", "prompts")
CLAVE_BORRADOR = "formulario_borrador"


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ defaults
def _defaults_por_tipo(form: dict[str, Any]) -> dict[str, Any]:
    """Valores por defecto al elegir tipo (P22): plataformas, duracion, voz."""
    tipo = form.get("tipo") or ""
    cambios: dict[str, Any] = {}
    if tipo == "video":
        cambios = {"plataformas": ["youtube"], "duracion_segundos": 30, "voz": True, "subtitulos": True}
    elif tipo == "secuencia_animacion":
        cambios = {"plataformas": ["shorts"], "duracion_segundos": 30, "voz": False, "subtitulos": False}
    elif tipo == "set_publicitario":
        cambios = {"plataformas": ["instagram_post"], "cantidad": 3, "voz": False, "subtitulos": False}
    return cambios


def normalizar(formulario: dict[str, Any]) -> dict[str, Any]:
    f = dict(formulario or {})
    tipo = f.get("tipo") if f.get("tipo") in TIPOS_FORM else ""
    if tipo and not f.get("plataformas"):
        f["plataformas"] = _defaults_por_tipo({"tipo": tipo}).get("plataformas", [])
    if tipo in ("video", "secuencia_animacion") and not f.get("duracion_segundos"):
        f["duracion_segundos"] = 30
    if tipo == "set_publicitario" and not f.get("cantidad"):
        f["cantidad"] = 3
    if tipo and "voz" not in f:
        f["voz"] = tipo == "video"
    if "subtitulos" not in f:
        f["subtitulos"] = bool(f.get("voz")) and tipo != "set_publicitario"
    if not f.get("idioma"):
        f["idioma"] = "es"
    if not f.get("texto_modo"):
        f["texto_modo"] = "ia"
    if "usar_personaje" not in f:
        f["usar_personaje"] = True
    return f


# ------------------------------------------------------------------ validar
def validar_formulario(formulario: dict[str, Any], db: Any = None) -> dict[str, str]:
    """Errores por campo (clave i18n del frontend). Vacio = todo valido."""
    f = formulario or {}
    errores: dict[str, str] = {}
    nombre = str(f.get("nombre") or "").strip()
    if not nombre:
        errores["nombre"] = "nombre_requerido"
    elif len(nombre) > 60:
        errores["nombre"] = "nombre_largo"
    marca_id = f.get("marca_id")
    if not marca_id:
        errores["marca_id"] = "marca_requerida"
    elif db is not None and db.get(Marca, int(marca_id)) is None:
        errores["marca_id"] = "marca_no_encontrada"
    descripcion = str(f.get("descripcion") or "").strip()
    if not descripcion:
        errores["descripcion"] = "descripcion_requerida"
    elif len(descripcion) > 2000:
        errores["descripcion"] = "descripcion_larga"
    tipo = f.get("tipo") or ""
    if tipo not in TIPOS_FORM:
        errores["tipo"] = "tipo_requerido" if not tipo else "tipo_invalido"
    plataformas = f.get("plataformas") or []
    if not plataformas:
        errores["plataformas"] = "plataformas_requeridas"
    elif any(p not in PLATAFORMAS_FORM for p in plataformas):
        errores["plataformas"] = "plataforma_invalida"
    duracion = f.get("duracion_segundos")
    if tipo in ("video", "secuencia_animacion"):
        if not duracion or int(duracion) <= 0:
            errores["duracion_segundos"] = "duracion_requerida"
        elif set(plataformas) & {"shorts", "reels"} and int(duracion) > 60:
            errores["duracion_segundos"] = "duracion_max_shorts"
    if tipo == "set_publicitario":
        cantidad = f.get("cantidad")
        if cantidad is not None and not (1 <= int(cantidad) <= 20):
            errores["cantidad"] = "cantidad_invalida"
    if f.get("idioma") and f.get("idioma") not in ("es", "en"):
        errores["idioma"] = "idioma_invalido"
    elif not f.get("idioma"):
        errores["idioma"] = "idioma_requerido"
    modo = f.get("texto_modo") or "ia"
    if modo not in TEXTO_MODOS:
        errores["texto_modo"] = "texto_invalido"
    elif modo == "guion" and not str(f.get("guion") or "").strip():
        errores["texto_modo"] = "guion_requerido"
    elif modo == "prompts" and not [l for l in str(f.get("prompts_texto") or "").splitlines() if l.strip()]:
        errores["texto_modo"] = "prompts_requeridos"
    return errores


# ------------------------------------------------------------------ borrador
def obtener_borrador(db: Any) -> dict[str, Any]:
    fila = db.get(Ajuste, CLAVE_BORRADOR)
    if fila is None or not (fila.valor or "").strip():
        return {}
    try:
        datos = json.loads(fila.valor)
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def guardar_borrador(db: Any, formulario: dict[str, Any]) -> None:
    valor = json.dumps(formulario or {}, ensure_ascii=False)
    fila = db.get(Ajuste, CLAVE_BORRADOR)
    if fila is None:
        db.add(Ajuste(clave=CLAVE_BORRADOR, valor=valor, actualizado_en=_ahora()))
    else:
        fila.valor = valor
        fila.actualizado_en = _ahora()
    db.commit()


# ------------------------------------------------------------------ agente
_CAMPOS_ORDEN = ["descripcion", "nombre", "tipo", "plataformas", "duracion_segundos", "cantidad", "idioma", "texto_modo"]

_PREGUNTAS_AGENTE = {
    "descripcion": (
        "Cuentame en una o dos frases que quieres mostrar.",
        "Tell me in one or two sentences what you want to show.",
    ),
    "nombre": ("Ponle un nombre al proyecto.", "Give the project a name."),
    "tipo": ("Elige el tipo de proyecto.", "Choose the project type."),
    "plataformas": (
        "Elige al menos un lugar donde publicar.",
        "Choose at least one place to publish.",
    ),
    "duracion_segundos": ("Cuanto dura? 15, 30, 60 segundos o 3 minutos.", "How long? 15, 30, 60 seconds or 3 minutes."),
    "cantidad": ("Cuantas piezas quieres? (1 a 20)", "How many pieces? (1 to 20)"),
    "idioma": ("En que idioma va? Espanol o English.", "Which language? Espanol or English."),
    "texto_modo": (
        "Como quieres el texto: que la IA lo escriba, tu guion o tus prompts.",
        "How do you want the text: AI writes it, your script, or your prompts.",
    ),
}


def _siguiente_campo(form: dict[str, Any]) -> Optional[str]:
    for campo in _CAMPOS_ORDEN:
        if campo == "duracion_segundos" and form.get("tipo") not in ("video", "secuencia_animacion"):
            continue
        if campo == "cantidad" and form.get("tipo") != "set_publicitario":
            continue
        valor = form.get(campo)
        if valor is None or valor == "" or valor == []:
            return campo
    return None


def _opciones(campo: Optional[str]) -> list[Any]:
    return {
        "tipo": list(TIPOS_FORM),
        "plataformas": list(PLATAFORMAS_FORM),
        "duracion_segundos": [15, 30, 60, 180],
        "idioma": ["es", "en"],
        "texto_modo": list(TEXTO_MODOS),
        "cantidad": [3, 6, 10],
    }.get(campo or "", [])


def _detectar_actualizaciones(form: dict[str, Any], mensaje: str) -> dict[str, Any]:
    """Simulado: reconoce tipo/plataformas/duracion/idioma en el mensaje y,
    si no, lo guarda en el campo que falta (descripcion/nombre/cantidad)."""
    texto = (mensaje or "").strip()
    bajo = texto.lower()
    cambios: dict[str, Any] = {}
    if not texto:
        return cambios
    if bajo in ("no se", "no sé", "nose", "no lo se"):
        siguiente = _siguiente_campo(form)
        if siguiente == "tipo":
            cambios["tipo"] = "video"
            cambios.update(_defaults_por_tipo({**form, "tipo": "video"}))
        elif siguiente == "plataformas":
            cambios["plataformas"] = _defaults_por_tipo(form).get("plataformas", ["youtube"])
        elif siguiente == "duracion_segundos":
            cambios["duracion_segundos"] = 30
        elif siguiente == "idioma":
            cambios["idioma"] = "es"
        elif siguiente == "cantidad":
            cambios["cantidad"] = 3
        elif siguiente == "nombre":
            base = re.sub(r"[^a-z0-9 ]", "", str(form.get("descripcion") or "").lower()).split()
            cambios["nombre"] = (" ".join(base[:3]).title() or "Mi proyecto")[:60]
        elif siguiente == "texto_modo":
            cambios["texto_modo"] = "ia"
        return cambios

    # Tipo por palabras clave.
    tipo = None
    if any(p in bajo for p in ("campana", "publicitar", "anuncio", "set de imagenes")):
        tipo = "set_publicitario"
    elif any(p in bajo for p in ("carrusel", "animac", "secuencia", "diapositiva")):
        tipo = "secuencia_animacion"
    elif "video" in bajo:
        tipo = "video"
    if tipo:
        cambios["tipo"] = tipo
        cambios.update(_defaults_por_tipo({**form, "tipo": tipo}))
        return cambios

    # Plataformas por palabras clave.
    plats = [p for p in ("youtube", "shorts", "tiktok", "reels", "instagram", "facebook") if p in bajo]
    if plats:
        normas = []
        for p in plats:
            if p == "instagram":
                normas.append("instagram_post")
            elif p == "reels":
                normas.append("reels")
            else:
                normas.append(p)
        cambios["plataformas"] = list(dict.fromkeys(normas))
        return cambios

    # Duracion: "3 min", "30 segundos", "60s" o numero solo si es el campo que falta.
    m = re.search(r"(\d+)\s*(minutos|min|segundos|segundo|seg|s)\b", bajo)
    if m:
        n = int(m.group(1))
        cambios["duracion_segundos"] = n * 60 if m.group(2).startswith("min") else n
        return cambios
    if bajo in ("15", "30", "60", "180") and _siguiente_campo(form) == "duracion_segundos":
        cambios["duracion_segundos"] = int(bajo)
        return cambios

    # Idioma.
    if "ingles" in bajo or "english" in bajo:
        cambios["idioma"] = "en"
        return cambios
    if "espanol" in bajo or "español" in bajo:
        cambios["idioma"] = "es"
        return cambios

    # Texto libre hacia el campo que falta.
    siguiente = _siguiente_campo(form)
    if siguiente == "descripcion":
        cambios["descripcion"] = texto[:2000]
    elif siguiente == "nombre":
        cambios["nombre"] = texto[:60]
    elif siguiente == "cantidad":
        m2 = re.search(r"\d+", bajo)
        if m2:
            cambios["cantidad"] = max(1, min(20, int(m2.group())))
    elif siguiente == "duracion_segundos":
        m2 = re.search(r"\d+", bajo)
        if m2:
            cambios["duracion_segundos"] = int(m2.group())
    elif siguiente == "texto_modo":
        if "guion" in bajo:
            cambios["texto_modo"] = "guion"
        elif "prompt" in bajo:
            cambios["texto_modo"] = "prompts"
        elif "ia" in bajo:
            cambios["texto_modo"] = "ia"
    return cambios


def ayuda(db: Any, formulario: dict[str, Any], mensaje: str, aprobado_gasto: bool = False) -> dict[str, Any]:
    """Agente 'Ayudame a llenarlo' (P22): pregunta solo lo que falta y llena
    campos en vivo. Nunca crea el proyecto por la persona."""
    form = normalizar(formulario or {})
    idioma = form.get("idioma") or "es"
    idx = 1 if idioma == "en" else 0
    real = not get_config().modo_simulado
    if real and not aprobado_gasto:
        siguiente = _siguiente_campo(form)
        return {
            "respuesta": "", "campos_actualizados": {},
            "siguiente_campo": siguiente, "opciones": _opciones(siguiente),
            "requiere_aprobacion": True,
        }
    if real:
        try:
            from ..adaptadores.cadena import get_cadena

            prompt = (
                "Eres el agente que ayuda a llenar un formulario de proyecto. "
                f"Formulario actual: {json.dumps(form, ensure_ascii=False)[:1200]}. "
                f"Mensaje de la persona: {mensaje}. "
                'Responde SOLO JSON {"respuesta":"...","campos_actualizados":{...}} '
                "con los campos a llenar (mismos nombres). Nunca inventes precios ni telefonos."
            )
            r = get_cadena("texto").ejecutar(instrucciones=prompt, idioma=idioma)
            if r.ok and (r.datos.get("texto") or "").strip():
                limpio = r.datos["texto"].strip().strip("`")
                if limpio.lower().startswith("json"):
                    limpio = limpio[4:].strip()
                datos = json.loads(limpio)
                if isinstance(datos, dict) and isinstance(datos.get("campos_actualizados"), dict):
                    fusion = {**form, **datos["campos_actualizados"]}
                    siguiente = _siguiente_campo(fusion)
                    return {
                        "respuesta": str(datos.get("respuesta") or ""),
                        "campos_actualizados": datos["campos_actualizados"],
                        "siguiente_campo": siguiente,
                        "opciones": _opciones(siguiente),
                    }
        except Exception:
            pass  # stub/fallo -> logica simulada de abajo

    cambios = _detectar_actualizaciones(form, mensaje)
    fusion = {**form, **cambios}
    siguiente = _siguiente_campo(fusion)
    if siguiente is None:
        respuesta = (
            "Ya esta todo. Revisalo y pulsa Crear proyecto."
            if idx == 0 else "Everything is ready. Review it and press Create project."
        )
    else:
        respuesta = _PREGUNTAS_AGENTE.get(siguiente, ("", ""))[idx]
    return {
        "respuesta": respuesta,
        "campos_actualizados": cambios,
        "siguiente_campo": siguiente,
        "opciones": _opciones(siguiente),
    }


# ------------------------------------------------------------------ crear
def _escribir_brief(proyecto: Proyecto, form: dict[str, Any]) -> None:
    carpeta = Path(proyecto.carpeta_ruta) / "00_brief"
    carpeta.mkdir(parents=True, exist_ok=True)
    sin_b64 = {
        k: ([{"nombre": i.get("nombre", "")} for i in v] if k == "imagenes" else v)
        for k, v in form.items()
    }
    (carpeta / "brief.json").write_text(
        json.dumps(sin_b64, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lineas = [
        f"# {form.get('nombre', '')}",
        "",
        f"- Tipo: {form.get('tipo', '')}",
        f"- Donde se publica: {', '.join(form.get('plataformas') or [])}",
        f"- Duracion: {form.get('duracion_segundos') or '-'} s",
        f"- Idioma: {form.get('idioma', '')}",
        f"- Texto: {form.get('texto_modo', '')}",
        "",
        "## Descripcion",
        str(form.get("descripcion") or ""),
    ]
    if form.get("guion"):
        lineas += ["", "## Guion", str(form["guion"])]
    if form.get("prompts_texto"):
        lineas += ["", "## Prompts", str(form["prompts_texto"])]
    (carpeta / "brief.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")


def _segundo_a_segundo(accion: str, duracion: float) -> str:
    mitad = max(1, int(duracion) // 2)
    total = max(mitad + 1, int(duracion))
    return f"0 a {mitad} s: {accion}. {mitad} a {total} s: continua el movimiento con el personaje de referencia."


def crear_desde_formulario(db: Any, formulario: dict[str, Any], aprobado_gasto: bool = False) -> dict[str, Any]:
    """Crea proyecto + brief + referencias + lista/preguia en Paso 2 (P22)."""
    form = normalizar(formulario or {})
    errores = validar_formulario(form, db)
    if errores:
        return {"errores": errores}

    tipo = form["tipo"]
    necesita_escritor = form.get("texto_modo") in ("ia", "guion")
    if necesita_escritor and not get_config().modo_simulado and not aprobado_gasto:
        return {"requiere_aprobacion": True}

    marca = db.get(Marca, int(form["marca_id"]))
    personaje = db.query(guia_svc.Personaje).filter_by(marca_id=marca.id).first()
    ficha = guia_svc._ficha_personaje(personaje)
    brand_kit = {
        "marca": marca.nombre,
        "tono": getattr(marca, "tono_texto", "") or "",
        "paleta": getattr(marca, "paleta", {}) or {},
        "referencia": str((form.get("imagenes") or [{}])[0].get("nombre") or "") if form.get("imagenes") else "",
    }
    contexto = {
        "para_quien": "", "que_sentir": "", "lugar": "",
        "duracion": f"{form.get('duracion_segundos') or ''} segundos", "cta": "",
    }

    escenas: list[dict[str, Any]] = []
    modo_escenas = ""
    if form.get("texto_modo") == "prompts":
        lineas = [l.strip() for l in str(form.get("prompts_texto") or "").splitlines() if l.strip()]
        escenas = [{"que_pasa": l, "prompt_imagen": l, "texto_voz": ""} for l in lineas]
        modo_escenas = "prompts"
    elif necesita_escritor:
        historia = str(form.get("guion") or form.get("descripcion") or "")
        cantidad = int(form.get("cantidad") or 6) if tipo == "set_publicitario" else 6
        escenas, modo_escenas = guia_svc.escribir_escenas(
            contexto, historia, tipo, cantidad, ficha, brand_kit, aprobado_gasto
        )

    from .proyectos import crear_proyecto as _crear_proyecto

    plataformas = list(form.get("plataformas") or [])
    formato = FORMATO_POR_PLATAFORMA.get(plataformas[0], "") if plataformas else ""
    proyecto = _crear_proyecto(
        db, int(form["marca_id"]),
        nombre=str(form["nombre"]).strip(), tipo=tipo,
        plataformas=plataformas,
        cantidad=int(form.get("cantidad") or 3) if tipo == "set_publicitario" else 6,
        formato=formato, idea=str(form.get("descripcion") or ""),
        carpeta_base=str(form.get("carpeta_base") or ""),
    )

    _escribir_brief(proyecto, form)

    items_ref = list(form.get("imagenes") or [])
    if form.get("usar_personaje"):
        items_ref.append({"nombre": "personaje_marca", "nota": "Usar el personaje de la marca"})
    if items_ref:
        guardar_referencias(db, proyecto.id, items_ref)

    if escenas:
        lista = ListaPrompts(proyecto_id=proyecto.id, version=1, tipo=tipo)
        db.add(lista)
        db.flush()
        duracion = float(form.get("duracion_segundos") or 3)
        for i, esc in enumerate(escenas, 1):
            # Si el guion trae tiempos explicitos (tabla por tiempo), se respetan;
            # si no, se calculan para video y quedan vacios para secuencia.
            seg2 = esc.get("segundo_a_segundo") or (
                _segundo_a_segundo(esc["que_pasa"], duracion) if tipo == "video" else ""
            )
            db.add(ListaFila(
                lista_id=lista.id, numero=i,
                que_pasa=esc["que_pasa"], prompt_imagen=esc["prompt_imagen"],
                segundo_a_segundo=seg2,
                empieza_desde="ancla" if i == 1 else "ultimo_cuadro_anterior",
                sonido_texto=esc.get("texto_voz") or ("" if tipo == "set_publicitario" else "[COMPLETAR: voz]"),
                costo=0.0, estado="pendiente",
            ))
        db.flush()
        guia_svc._guardar_lista_json(
            proyecto, lista,
            db.query(ListaFila).filter_by(lista_id=lista.id).order_by(ListaFila.numero).all(),
        )

    # Sembrar la Guia en el Paso 2 (Plan) con todo ya lleno.
    paso = guia_svc._paso_actual(db, proyecto)
    datos = dict(paso.datos or {})
    datos["idea"] = str(form.get("descripcion") or "")
    datos["guion"] = str(form.get("guion") or "")
    datos["resumen"] = [str(form.get("descripcion") or "")]
    paso.datos = datos
    db.flush()
    cantidad_plan = len(escenas) if escenas else (int(form.get("cantidad") or 3) if tipo == "set_publicitario" else 6)
    guia_svc.armar_plan(db, proyecto.id, [str(form.get("descripcion") or "")], cantidad_plan)
    # armar_plan avanzo y commiteo; refrescar proyecto.
    db.refresh(proyecto)
    return {
        "proyecto_id": proyecto.id,
        "carpeta_ruta": proyecto.carpeta_ruta,
        "paso_actual": 2,
        "escenas_modo": modo_escenas,
        "proyecto": {
            "id": proyecto.id, "nombre": proyecto.nombre, "tipo": proyecto.tipo,
            "carpeta_ruta": proyecto.carpeta_ruta, "estado": proyecto.estado,
        },
    }
