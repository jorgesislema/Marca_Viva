"""Guia de creacion (P19): de la idea al paquete, paso a paso.

Una sola pantalla "Guia" dentro del proyecto: barra de pasos, un solo boton
grande por paso (Aprobar y seguir), y a un lado Editar y Pedir otra version.
Nada avanza ni gasta sin ese boton. `MODO_SIMULADO=true` funciona igual con
costo 0. No inventa datos de la marca (precios, telefonos): deja `[COMPLETAR]`.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT, get_config
from ..models import (
    Brief, GuiaPaso, ListaFila, ListaPrompts, Marca, Personaje, Pieza, Proyecto,
)
from ..agentes.produccion import Produccion

# Pasos por tipo (P19 tabla). Los nombres son claves i18n.
PASOS_TIPO: dict[str, list[str]] = {
    "video": ["guia_idea", "guia_plan", "guia_lista", "guia_referencias",
              "guia_toma", "guia_audio", "guia_revision", "guia_paquete"],
    "secuencia_animacion": ["guia_idea", "guia_plan", "guia_lista", "guia_referencias",
                            "guia_imagen", "guia_animacion", "guia_revision", "guia_paquete"],
    "set_publicitario": ["guia_idea", "guia_plan", "guia_lista", "guia_textos",
                         "guia_imagen", "guia_variantes", "guia_revision", "guia_paquete"],
}

# Preguntas de la entrevista (Paso 1). Maximo 7. Una por vez.
_PREGUNTAS: list[dict[str, str]] = [
    {"clave": "para_quien", "pregunta": "guia_preg_para_quien",
     "sugerencias": ["guia_sug_cliente", "guia_sug_publico", "guia_sug_marca"]},
    {"clave": "que_sentir", "pregunta": "guia_preg_que_sentir",
     "sugerencias": ["guia_sug_alegria", "guia_sug_confianza", "guia_sug_curiosidad"]},
    {"clave": "inicio", "pregunta": "guia_preg_inicio",
     "sugerencias": ["guia_sug_logo", "guia_sug_producto", "guia_sug_personaje"]},
    {"clave": "final", "pregunta": "guia_preg_final",
     "sugerencias": ["guia_sug_cta", "guia_sug_logo_final", "guia_sug_producto_final"]},
    {"clave": "lugar", "pregunta": "guia_preg_lugar",
     "sugerencias": ["guia_sug_tienda", "guia_sug_casa", "guia_sug_exterior"]},
    {"clave": "duracion", "pregunta": "guia_preg_duracion",
     "sugerencias": ["guia_sug_15s", "guia_sug_30s", "guia_sug_60s"]},
    {"clave": "cta", "pregunta": "guia_preg_cta",
     "sugerencias": ["guia_sug_comprar", "guia_sug_probar", "guia_sug_seguir"]},
]

_ENCUADRES = ("plano general", "plano medio", "primer plano", "plano detalle")


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _pasos(tipo: str) -> list[str]:
    return PASOS_TIPO.get(tipo, PASOS_TIPO["video"])


def _archivo_guia(proyecto_id: int) -> Path:
    return PROJECT_ROOT / "storage" / "proyectos" / "_guia" / f"{proyecto_id}.json"


def _guardar_estado_proyecto(proyecto: Proyecto, paso: int, siguiente: str = "") -> None:
    """Actualiza ESTADO_PROYECTO.md (relevo: donde quedo, siguiente, gasto)."""
    try:
        ruta = Path(proyecto.carpeta_ruta) / "ESTADO_PROYECTO.md"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(
            "# ESTADO_PROYECTO.md\n\n"
            f"- Proyecto: {proyecto.nombre} ({proyecto.tipo})\n"
            f"- Marca: {proyecto.marca_id}\n"
            f"- Paso de la guia: {paso}\n"
            f"- Siguiente paso: {siguiente or 'por definir'}\n"
            f"- Gasto: {proyecto.gasto_dinero} USD / {proyecto.gasto_creditos} creditos\n",
            encoding="utf-8",
        )
    except OSError:
        pass


def _paso_actual(db, proyecto: Proyecto) -> GuiaPaso:
    paso = db.query(GuiaPaso).filter_by(proyecto_id=proyecto.id).order_by(GuiaPaso.paso.desc()).first()
    if paso is None:
        paso = GuiaPaso(proyecto_id=proyecto.id, paso=1, estado="en_curso", datos={})
        db.add(paso)
        db.flush()
    return paso


def _avanzar_paso(db, proyecto: Proyecto, destino: int) -> GuiaPaso:
    """Marca el paso actual como aprobado y avanza al destino (P19).

    Sin esto el paso quedaba siempre en 1 y la pantalla Guia no salia del
    Paso 1. Se conserva `datos` (idea, resumen, plan) en la misma fila.
    """
    paso = _paso_actual(db, proyecto)
    if destino > paso.paso:
        paso.aprobado_en = _ahora()
        paso.paso = destino
    paso.estado = "en_curso"
    paso.actualizado_en = _ahora()
    _guardar_estado_proyecto(proyecto, paso.paso, f"Paso {paso.paso} de la guia.")
    return paso


def _lista_activa(db, proyecto_id: int) -> Optional[ListaPrompts]:
    return db.query(ListaPrompts).filter_by(proyecto_id=proyecto_id).order_by(
        ListaPrompts.version.desc()
    ).first()


def _refrescar_lista_json(db, proyecto_id: int) -> None:
    """Reescribe `lista_prompts.json` con el estado actual de la lista (P19)."""
    try:
        lista = _lista_activa(db, proyecto_id)
        proyecto = db.get(Proyecto, proyecto_id)
        if lista is None or proyecto is None:
            return
        filas = db.query(ListaFila).filter_by(lista_id=lista.id).order_by(ListaFila.numero).all()
        _guardar_lista_json(proyecto, lista, filas)
    except (OSError, ValueError):
        pass


def _copiar_version_siguiente(db, lista: ListaPrompts, proyecto_id: int) -> ListaPrompts:
    """Crea la version siguiente copiando las filas (la anterior no se pierde)."""
    nueva = ListaPrompts(proyecto_id=proyecto_id, version=lista.version + 1, tipo=lista.tipo)
    db.add(nueva)
    db.flush()
    for f in db.query(ListaFila).filter_by(lista_id=lista.id).order_by(ListaFila.numero).all():
        db.add(ListaFila(
            lista_id=nueva.id, numero=f.numero, que_pasa=f.que_pasa,
            prompt_imagen=f.prompt_imagen, segundo_a_segundo=f.segundo_a_segundo,
            empieza_desde=f.empieza_desde, sonido_texto=f.sonido_texto,
            costo=f.costo, estado=f.estado, intentos=f.intentos,
            marcada_revisor=f.marcada_revisor, resultado_ruta=f.resultado_ruta,
            puntajes=f.puntajes, continuidad=f.continuidad,
            continuidad_detalle=f.continuidad_detalle, gasto=f.gasto,
        ))
    db.flush()
    return nueva


def _fila_activa_editable(db, proyecto_id: int, fila_id: int) -> tuple[ListaPrompts, ListaFila]:
    """Devuelve (lista_activa, fila) creando version nueva si esta congelada."""
    lista = _lista_activa(db, proyecto_id)
    if lista is None:
        raise ValueError("No hay lista.")
    fila = db.get(ListaFila, fila_id)
    if fila is None or fila.lista_id != lista.id:
        raise ValueError("Fila no encontrada.")
    if lista.congelada_en is not None:
        numero = fila.numero
        lista = _copiar_version_siguiente(db, lista, proyecto_id)
        fila = db.query(ListaFila).filter_by(lista_id=lista.id, numero=numero).first()
    return lista, fila


# Si la idea ya menciona un dato, no se pregunta de nuevo (P19 Paso 1).
_PREGUNTA_PALABRAS: dict[str, list[str]] = {
    "para_quien": ["para quien", "para clientes", "clientes", "publico"],
    "que_sentir": ["debe sentir", "alegria", "confianza", "curiosidad", "sentir"],
    "inicio": ["al inicio", "empieza con", "comienza con"],
    "final": ["al final", "termina con", "cierra con"],
    "lugar": ["lugar:", "en una cafeteria", "en la tienda", "en casa", "al aire libre"],
    "duracion": ["duracion", "segundos"],
    "cta": ["llamado a la accion", "debe hacer", "comprar", "probar"],
}


def _respuesta_falta(datos: dict, clave: str) -> bool:
    if (datos.get(clave) or "").strip():
        return False
    idea = (datos.get("idea") or "").lower()
    return not any(p in idea for p in _PREGUNTA_PALABRAS.get(clave, []))


def _siguiente_pregunta(datos: dict) -> Optional[dict]:
    """La IA pregunta SOLO lo que falta, una por vez, maximo 7."""
    for p in _PREGUNTAS:
        if _respuesta_falta(datos, p["clave"]):
            return p
    return None


def estado_guia(db, proyecto_id: int) -> dict[str, Any]:
    """Estado de la guia (paso actual, resumen de idea, lista activa)."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    paso = _paso_actual(db, proyecto)
    lista = db.query(ListaPrompts).filter_by(proyecto_id=proyecto_id).order_by(
        ListaPrompts.version.desc()
    ).first()
    filas: list[dict] = []
    if lista:
        filas = [
            _fila_salida(f) for f in db.query(ListaFila).filter_by(lista_id=lista.id)
            .order_by(ListaFila.numero).all()
        ]
    return {
        "proyecto_id": proyecto_id,
        "tipo": proyecto.tipo,
        "pasos": _pasos(proyecto.tipo),
        "paso_actual": paso.paso,
        "paso_estado": paso.estado,
        "datos": paso.datos or {},
        "lista": {"id": lista.id, "version": lista.version, "congelada": lista.congelada_en is not None}
        if lista else None,
        "filas": filas,
    }


def guardar_idea(db, proyecto_id: int, texto: str) -> dict[str, Any]:
    """Paso 1: guarda la idea y devuelve la siguiente pregunta o el resumen."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    paso = _paso_actual(db, proyecto)
    datos = dict(paso.datos or {})
    datos["idea"] = texto.strip()
    paso.datos = datos
    paso.actualizado_en = _ahora()
    # La idea inicial puede ser un guion pegado: detectar "Accion:".
    p = _siguiente_pregunta(datos)
    if p is None:
        # Guardar el resumen para mostrarlo/aprobarlo en el Paso 1 (persiste).
        datos["resumen"] = _resumen_idea(datos)["resumen"]
        paso.datos = dict(datos)
    db.commit()
    if p:
        return {"pregunta": p["pregunta"], "clave": p["clave"],
                "sugerencias": p["sugerencias"], "resumen": None}
    return _resumen_idea(datos)


def guardar_respuesta(db, proyecto_id: int, clave: str, valor: str) -> dict[str, Any]:
    """Paso 1: guarda una respuesta y devuelve la siguiente pregunta o el resumen."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    paso = _paso_actual(db, proyecto)
    datos = dict(paso.datos or {})
    datos[clave] = valor.strip()
    paso.datos = datos
    paso.actualizado_en = _ahora()
    p = _siguiente_pregunta(datos)
    if p is None:
        datos["resumen"] = _resumen_idea(datos)["resumen"]
        paso.datos = dict(datos)
    db.commit()
    if p:
        return {"pregunta": p["pregunta"], "clave": p["clave"],
                "sugerencias": p["sugerencias"], "resumen": None}
    return _resumen_idea(datos)


def _resumen_idea(datos: dict) -> dict[str, Any]:
    """Resumen de la idea en 5 lineas para aprobar o corregir."""
    idea = (datos.get("idea") or "").strip()
    lineas = [idea[:120] if idea else "[COMPLETAR: idea]"]
    claves = ["para_quien", "que_sentir", "inicio", "final", "lugar"]
    etiquetas = {
        "para_quien": "Para quien", "que_sentir": "Que debe sentir",
        "inicio": "Al inicio", "final": "Al final", "lugar": "Lugar",
    }
    for c in claves:
        v = (datos.get(c) or "").strip()
        if v:
            lineas.append(f"{etiquetas[c]}: {v[:90]}")
    # Nunca inventa datos de la marca: dejar [COMPLETAR] si falta.
    return {"resumen": lineas, "pregunta": None, "clave": None, "sugerencias": []}


def armar_plan(
    db, proyecto_id: int, resumen_aprobado: list[str], cantidad_pedida: int | None = None
) -> dict[str, Any]:
    """Paso 2: propone cantidad, duracion, formatos y costo estimado."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    paso = _paso_actual(db, proyecto)
    datos = dict(paso.datos or {})
    # Un resumen vacio NO borra el resumen de la entrevista (bug corregido).
    if resumen_aprobado:
        datos["resumen"] = resumen_aprobado
    config = get_config()
    es_set = proyecto.tipo == "set_publicitario"
    base = cantidad_pedida if cantidad_pedida is not None else (proyecto.cantidad or (3 if es_set else 6))
    cantidad = max(4 if not es_set else 1, min(10 if not es_set else 20, int(base)))
    duracion = 3.0 if not es_set else 0.0
    plan = {
        "cantidad": cantidad,
        "duracion": duracion,
        "formatos": ["16:9", "9:16"] if not es_set else ["1:1", "9:16", "16:9"],
        "costo_estimado": 0.0,
        "costo_imagenes": 0.0,
        "costo_video_ia": 0.0,
        "video_ia": proyecto.tipo == "video",
        "margen": getattr(config.settings, "margen_repetir", 0.0),
    }
    datos["plan"] = plan
    paso.datos = datos
    paso.estado = "en_curso"
    paso.actualizado_en = _ahora()
    db.flush()
    _avanzar_paso(db, proyecto, 2)
    db.commit()
    return plan


def crear_lista(db, proyecto_id: int, plan: dict[str, Any], aprobado_gasto: bool = False) -> dict[str, Any]:
    """Paso 3: escribe las escenas (P21 T3) y guarda la lista en JSON."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")

    cantidad = int(plan.get("cantidad") or 6)
    duracion = float(plan.get("duracion") or 3)
    personaje = db.query(Personaje).filter_by(marca_id=proyecto.marca_id).first()
    ficha = _ficha_personaje(personaje)
    marca = db.get(Marca, proyecto.marca_id)
    nombre_marca = marca.nombre if marca is not None else "[COMPLETAR: marca]"
    brand_kit = {
        "marca": nombre_marca,
        "tono": getattr(marca, "tono_texto", "") if marca else "",
        "paleta": getattr(marca, "paleta", {}) if marca else {},
        "referencia": _referencia_principal(proyecto),
    }

    # P21 T2: contexto e historia son cosas distintas. El resumen aprobado es
    # solo lectura; las escenas las escribe el escritor desde la historia.
    paso_datos = dict(_paso_actual(db, proyecto).datos or {})
    contexto, historia = _contexto_y_historia(paso_datos)
    # Si el formulario guardo un guion completo en el brief, ese manda sobre
    # la idea corta de la entrevista (el guion del usuario no se pierde).
    guion_brief = _guion_desde_brief(proyecto)
    if guion_brief:
        historia = guion_brief
    elif paso_datos.get("guion"):
        historia = str(paso_datos["guion"])

    # Generar ANTES de crear la lista: si la IA falla, no queda lista a medias.
    escenas, modo_escenas = escribir_escenas(
        contexto, historia, proyecto.tipo, cantidad, ficha, brand_kit, aprobado_gasto
    )

    previa = db.query(ListaPrompts).filter_by(proyecto_id=proyecto_id).order_by(
        ListaPrompts.version.desc()
    ).first()
    version = (previa.version + 1) if previa else 1
    lista = ListaPrompts(proyecto_id=proyecto_id, version=version, tipo=proyecto.tipo)
    db.add(lista)
    db.flush()

    filas: list[ListaFila] = []
    for i, esc in enumerate(escenas, 1):
        accion = esc["que_pasa"]
        if proyecto.tipo == "video":
            mitad = max(1, int(duracion) // 2)
            segundo = esc.get("segundo_a_segundo") or (
                f"0 a {mitad} s: {accion}. "
                f"{mitad} a {max(mitad + 1, int(duracion))} s: continua el movimiento."
            )
        else:
            segundo = esc.get("segundo_a_segundo") or ""
        fila = ListaFila(
            lista_id=lista.id, numero=i, que_pasa=accion,
            prompt_imagen=esc["prompt_imagen"], segundo_a_segundo=segundo,
            empieza_desde="ancla" if i == 1 else "ultimo_cuadro_anterior",
            sonido_texto=esc.get("texto_voz") or ("" if proyecto.tipo == "set_publicitario" else "[COMPLETAR: voz]"),
            costo=0.0, estado="pendiente",
        )
        db.add(fila)
        filas.append(fila)
    db.flush()

    # Guardar en 02_guion/lista_prompts.json (o 02_textos/).
    _guardar_lista_json(proyecto, lista, filas)

    _avanzar_paso(db, proyecto, 3)
    db.commit()
    return {"lista": {"id": lista.id, "version": version},
            "escenas_modo": modo_escenas,
            "filas": [_fila_salida(f) for f in filas]}


_ETIQUETAS_NO_ESCENA = ("para quien", "que debe sentir", "lugar", "al inicio", "que pasa", "empieza con")


def _guion_desde_brief(proyecto: Proyecto) -> str:
    """Guion completo guardado en 00_brief/brief.json (formulario P22).

    Al regenerar la lista desde la Guia, la historia sale del brief si la
    idea corta de la entrevista no trae los bloques (el guion no se pierde).
    """
    ruta = Path(proyecto.carpeta_ruta) / "00_brief" / "brief.json"
    if not ruta.exists():
        return ""
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return ""
    return str(datos.get("guion") or "")


def _contexto_y_historia(datos: dict[str, Any]) -> tuple[dict[str, str], str]:
    """Separa contexto (no es escena) de historia (si da escenas) (P21 T2)."""
    contexto = {
        k: str(datos.get(k) or "").strip()
        for k in ("para_quien", "que_sentir", "lugar", "duracion", "cta")
    }
    partes = [str(datos.get("idea") or "").strip()]
    for k in ("inicio", "final"):
        v = str(datos.get(k) or "").strip()
        if v and v not in partes[0]:
            partes.append(v)
    historia = ". ".join(p.rstrip(". ") for p in partes if p)
    return contexto, historia


def _prompt_concreto(accion: str, contexto: dict[str, str], marca_nombre: str, indice: int) -> str:
    lugar = (contexto.get("lugar") or "el espacio de la marca").strip()
    encuadre = _ENCUADRES[(indice - 1) % len(_ENCUADRES)]
    return (
        f"{lugar} con luz natural, {encuadre}: {accion}. "
        f"Marca {marca_nombre} segun su Brand Kit. "
        "El personaje de referencia, sin describirlo."
    )


def _validar_escenas(crudas: Any) -> list[dict[str, Any]] | None:
    if not isinstance(crudas, list) or not crudas:
        return None
    salida: list[dict[str, Any]] = []
    for e in crudas:
        if not isinstance(e, dict):
            return None
        que = str(e.get("que_pasa") or "").strip()
        prompt = str(e.get("prompt_imagen") or "").strip()
        if not que or not prompt:
            return None
        if que.lower().startswith(_ETIQUETAS_NO_ESCENA):
            return None
        salida.append({
            "que_pasa": que,
            "prompt_imagen": prompt,
            "texto_voz": str(e.get("texto_voz") or "")[:200],
            "segundo_a_segundo": str(e.get("segundo_a_segundo") or ""),
        })
    return salida


def _escenas_desde_guion_estructurado(
    historia: str, contexto: dict[str, str], marca_nombre: str, referencia: str = ""
) -> list[dict[str, Any]] | None:
    """Guion por bloques/escenas (P21/P22): respeta el texto de la persona.

    Formato esperado por bloque:
        Bloque 1 — Titulo (0:00–0:20)
        VOZ: "..."
        Pantalla: ...
        Robot: ...
    Cada bloque es una escena: `que_pasa` sale de la primera accion de
    Pantalla, `prompt_imagen` usa la direccion de Pantalla (+ Robot) y
    `texto_voz` es la linea VOZ completa. Sin bloques, devuelve None.
    """
    patron = re.compile(
        r"(?im)^\s*(?:bloque|escena|parte)\s*\d+\s*(?:[—:\-–]\s*)?(.*?)\s*"
        r"(?:\((\d{1,2}:\d{2})\s*[–—-]\s*(\d{1,2}:\d{2})\))?\s*$"
    )
    coincidencias = list(patron.finditer(historia or ""))
    if not coincidencias:
        return None
    escenas: list[dict[str, Any]] = []
    sonidos_globales: list[str] = []
    for idx, m in enumerate(coincidencias):
        ini = coincidencias[idx].start()
        fin = coincidencias[idx + 1].start() if idx + 1 < len(coincidencias) else len(historia)
        cuerpo = historia[m.end():fin]
        titulo_bloque = (m.group(1) or "").strip()
        t_ini, t_fin = m.group(2), m.group(3)
        # Segmentos por etiqueta VOZ/Pantalla/Robot/Nota/Sonido.
        segmentos: dict[str, str] = {}
        etiquetas = list(re.finditer(r"(?im)^\s*(VOZ|Pantalla|Robot|Nota|Sonido)\s*:\s*", cuerpo))
        for j, em in enumerate(etiquetas):
            hasta = etiquetas[j + 1].start() if j + 1 < len(etiquetas) else len(cuerpo)
            texto_seg = " ".join(cuerpo[em.end():hasta].split())
            clave_seg = em.group(1).lower()
            if clave_seg == "sonido":
                sonidos_globales.append(texto_seg)
            else:
                segmentos[clave_seg] = texto_seg
        pantalla = segmentos.get("pantalla", "")
        voz = segmentos.get("voz", "").strip().strip('"').strip()
        robot = segmentos.get("robot", "")
        if not pantalla and not voz:
            continue
        # que_pasa: primera accion de Pantalla (o de la VOZ), max 15 palabras.
        fuente = pantalla or voz
        frase = re.split(r"(?<=[.!?])\s+", fuente)[0]
        frase = re.sub(r"(?i)^(imagen ia|transicion a|transición a)\s*:\s*", "", frase).strip()
        que_pasa = " ".join(frase.split()[:15]).rstrip(".") + "."
        if pantalla:
            prompt = pantalla
            if robot:
                prompt += f" Robot: {robot}"
        else:
            prompt = _prompt_concreto(que_pasa, contexto, marca_nombre, len(escenas) + 1)
        if referencia:
            prompt += f" Imagen de referencia: {referencia} (de ahi sale el personaje de referencia)."
        escenas.append({
            "que_pasa": que_pasa,
            "prompt_imagen": prompt,
            "texto_voz": voz,
            "segundo_a_segundo": f"{t_ini} a {t_fin}: {que_pasa}" if t_ini and t_fin else "",
            "_titulo_bloque": titulo_bloque,
        })
    if not escenas:
        return None
    if sonidos_globales and escenas:
        escenas[-1]["texto_voz"] = (escenas[-1]["texto_voz"] + " Sonido: " + " ".join(sonidos_globales)).strip()
    for e in escenas:
        e.pop("_titulo_bloque", None)
    return escenas


def _escenas_desde_tabla_tiempo(
    historia: str, contexto: dict[str, str], marca_nombre: str, referencia: str = ""
) -> list[dict[str, Any]] | None:
    """Guion en tabla por tiempo (P22): respeta el texto de la persona.

    Formato esperado por escena (columnas Tiempo / VOZ / Visual / Sonido):

        0:00–0:12
        Gancho
        "VOZ literal (lee esto)."
        Imagen: ... (direccion visual)
        Campana suave. Texto: "..." (sonido / texto en pantalla)

    Cada bloque entre lineas de tiempo es una escena: `que_pasa` sale de la
    primera accion visual, `prompt_imagen` usa toda la direccion (visual +
    texto en pantalla) y `texto_voz` es la linea entre comillas. Sin tiempos,
    devuelve None para que la logica siga por otros caminos.
    """
    patron = re.compile(r"(?m)^\s*(\d{1,2}:\d{2})\s*[–—-]\s*(\d{1,2}:\d{2})\s*$")
    marcas = list(patron.finditer(historia or ""))
    if not marcas:
        return None
    escenas: list[dict[str, Any]] = []
    for idx, m in enumerate(marcas):
        ini = marcas[idx].end()
        fin = marcas[idx + 1].start() if idx + 1 < len(marcas) else len(historia)
        cuerpo = historia[ini:fin]
        lineas = [l.strip() for l in cuerpo.splitlines() if l.strip()]
        if not lineas:
            continue
        t_ini, t_fin = m.group(1), m.group(2)
        titulo = lineas[0]
        # VOZ: primera linea que es una cadena entre comillas (columna completa).
        idx_voz = next((i for i, l in enumerate(lineas) if re.fullmatch(r'".*"', l)), None)
        if idx_voz is not None:
            voz = lineas[idx_voz].strip('"').strip()
            direccion = lineas[idx_voz + 1:]
        else:
            voz = ""
            direccion = lineas[1:]
        if not direccion:
            direccion = [titulo]
        # que_pasa: primera accion visual, max 15 palabras.
        fuente = direccion[0]
        frase = re.split(r"(?<=[.!?])\s+", fuente)[0]
        frase = re.sub(r"(?i)^(imagen|pantalla|transici[oó]n|robot|mockup|aparece)\s*:\s*", "", frase).strip()
        que_pasa = " ".join(frase.split()[:15]).rstrip(".") + "."
        prompt = " ".join(direccion)
        if referencia:
            prompt += f" Imagen de referencia: {referencia} (de ahi sale el personaje de referencia)."
        escenas.append({
            "que_pasa": que_pasa,
            "prompt_imagen": prompt,
            "texto_voz": voz,
            "segundo_a_segundo": f"{t_ini} a {t_fin}: {que_pasa}" if t_ini and t_fin else "",
        })
    return escenas or None


def _referencia_principal(proyecto: Proyecto) -> str:
    """Primer archivo de imagen en 01_referencias (para nombrar en prompts)."""
    carpeta = Path(proyecto.carpeta_ruta) / "01_referencias"
    if not carpeta.is_dir():
        return ""
    for f in sorted(carpeta.iterdir()):
        if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            return f.name
    return ""


def _escenas_desde_dataset(tipo: str, cantidad: int, marca_nombre: str, historia: str) -> list[dict[str, Any]]:
    """Modo simulado P21: historias de ejemplo por tipo, adaptadas solo con
    el nombre de la marca."""
    ruta = PROJECT_ROOT / "dataset" / "escenas_ejemplo" / f"{tipo}.json"
    historias: list[dict[str, Any]] = []
    if ruta.exists():
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            historias = [h for h in datos.get("historias", []) if h.get("escenas")]
        except Exception:
            historias = []
    if not historias:
        return [{
            "que_pasa": "El personaje de referencia presenta el producto.",
            "prompt_imagen": _prompt_concreto(
                "El personaje de referencia presenta el producto.", {}, marca_nombre, 1
            ),
            "texto_voz": "",
        }] * cantidad
    idx = (sum(historia.encode("utf-8", errors="ignore")) + len(historia)) % len(historias)
    plantilla = historias[idx].get("escenas") or []
    escenas: list[dict[str, Any]] = []
    while len(escenas) < cantidad:
        for e in plantilla:
            if len(escenas) >= cantidad:
                break
            escenas.append({
                "que_pasa": str(e.get("que_pasa") or "").replace("{marca}", marca_nombre),
                "prompt_imagen": str(e.get("prompt_imagen") or "").replace("{marca}", marca_nombre),
                "texto_voz": str(e.get("texto_voz") or "").replace("{marca}", marca_nombre),
            })
    return escenas[:cantidad]


def _escenas_real(
    contexto: dict[str, str], historia: str, tipo: str, cantidad: int,
    ficha: str, brand_kit: dict[str, Any], marca_nombre: str,
) -> list[dict[str, Any]] | str | None:
    """Llama al modelo de texto configurado. Devuelve escenas, 'error' si el
    JSON vino mal tras 1 reintento, o None si no hay proveedor real (stub)."""
    from ..adaptadores.cadena import get_cadena

    prompt = (
        f"Escribe {cantidad} escenas para un proyecto {tipo} de la marca {marca_nombre}. "
        "UNA accion por escena (que_pasa maximo 15 palabras), orden inicio-medio-final, "
        "la escena N empieza donde termino la N-1, sin marcas ni personajes ajenos. "
        f"Contexto (NO son escenas, solo guian la escritura): {json.dumps(contexto, ensure_ascii=False)}. "
        f"Historia (esto SI da las escenas): {historia}. "
        f"Ficha (referencias, no describir rasgos): {ficha}. "
        f"Brand Kit: {json.dumps(brand_kit, ensure_ascii=False)}. "
        "El personaje se nombra 'el personaje de referencia' y NO se describe. "
        'Responde SOLO con JSON {"escenas":[{"que_pasa":"...","prompt_imagen":"...","texto_voz":"..."}]}'
    )
    for _intento in range(2):
        r = get_cadena("texto").ejecutar(instrucciones=prompt)
        if not r.ok:
            return None
        crudo = (r.datos.get("texto") or "").strip()
        try:
            limpio = crudo.strip().strip("`")
            if limpio.lower().startswith("json"):
                limpio = limpio[4:].strip()
            datos = json.loads(limpio)
            validadas = _validar_escenas(datos.get("escenas") if isinstance(datos, dict) else None)
            if validadas:
                return validadas[:cantidad]
        except Exception:
            continue
    return "error"


def escribir_escenas(
    contexto: dict[str, str],
    historia: str,
    tipo: str,
    cantidad: int,
    ficha: str,
    brand_kit: dict[str, Any],
    aprobado_gasto: bool = False,
) -> tuple[list[dict[str, Any]], str]:
    """Escritor de escenas (P21 T3). Devuelve (escenas, modo).

    Modos: guion (texto del usuario respetado), real (modelo de texto con
    gasto aprobado), simulado (dataset) o plantillas (real sin proveedor).
    """
    marca_nombre = str((brand_kit or {}).get("marca") or "[COMPLETAR: marca]")
    cantidad = max(1, int(cantidad or 6))

    del_guion = [
        a.strip() for a in re.findall(r"(?i)Accion\s*:\s*([^.\n]*?)(?:\.|\n|$)", historia or "") if a.strip()
    ]
    if del_guion:
        return (
            [
                {
                    "que_pasa": a,
                    "prompt_imagen": _prompt_concreto(a, contexto, marca_nombre, i + 1),
                    "texto_voz": " ".join(a.split()[:20]),
                }
                for i, a in enumerate(del_guion)
            ],
            "guion",
        )

    estructuradas = _escenas_desde_guion_estructurado(
        historia or "", contexto, marca_nombre,
        str((brand_kit or {}).get("referencia") or ""),
    )
    if estructuradas:
        return estructuradas, "guion"

    tabla = _escenas_desde_tabla_tiempo(
        historia or "", contexto, marca_nombre,
        str((brand_kit or {}).get("referencia") or ""),
    )
    if tabla:
        return tabla, "guion"

    if not get_config().modo_simulado:
        if not aprobado_gasto:
            raise ValueError("IA_REAL_SIN_APROBAR")
        res = _escenas_real(contexto, historia, tipo, cantidad, ficha, brand_kit, marca_nombre)
        if res == "error":
            raise ValueError("La IA no devolvio las escenas en un formato valido. Intenta de nuevo.")
        if res:
            return res, "real"
        return _escenas_desde_dataset(tipo, cantidad, marca_nombre, historia), "plantillas"

    return _escenas_desde_dataset(tipo, cantidad, marca_nombre, historia), "simulado"


def _ficha_personaje(personaje: Optional[Personaje]) -> str:
    if personaje is None:
        return "[COMPLETAR: ficha]"
    rasgos = list((personaje.rasgos_invariables or {}).keys())
    return "referencias de ancla y vista" + (f" rasgos: {', '.join(rasgos)}" if rasgos else "")


def _guardar_lista_json(proyecto: Proyecto, lista: ListaPrompts, filas: list[ListaFila]) -> None:
    sub = "02_textos" if proyecto.tipo == "set_publicitario" else "02_guion"
    carpeta = Path(proyecto.carpeta_ruta) / sub
    carpeta.mkdir(parents=True, exist_ok=True)
    datos = {
        "version": lista.version, "tipo": proyecto.tipo,
        "congelada": lista.congelada_en.isoformat() if lista.congelada_en else None,
        "filas": [
            {"numero": f.numero, "que_pasa": f.que_pasa, "prompt": f.prompt_imagen,
             "segundo_a_segundo": f.segundo_a_segundo, "empieza_desde": f.empieza_desde,
             "sonido_texto": f.sonido_texto, "costo": f.costo, "estado": f.estado}
            for f in filas
        ],
    }
    (carpeta / "lista_prompts.json").write_text(
        json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _fila_salida(f: ListaFila) -> dict[str, Any]:
    return {
        "id": f.id, "numero": f.numero, "que_pasa": f.que_pasa,
        "prompt_imagen": f.prompt_imagen, "segundo_a_segundo": f.segundo_a_segundo,
        "empieza_desde": f.empieza_desde, "sonido_texto": f.sonido_texto,
        "costo": f.costo, "estado": f.estado, "intentos": f.intentos,
        "marcada_revisor": f.marcada_revisor, "resultado_ruta": f.resultado_ruta,
        "puntajes": f.puntajes or {}, "continuidad": f.continuidad,
        "continuidad_detalle": f.continuidad_detalle or {}, "gasto": f.gasto,
    }


def _marcar_revisor(db, lista: ListaPrompts) -> None:
    """P16: el Revisor de Originalidad revisa los prompts. Marca marcas ajenas."""
    from ..servicios.originalidad import terminos_bloqueo

    bloqueo = terminos_bloqueo(db)
    filas = db.query(ListaFila).filter_by(lista_id=lista.id).all()
    for f in filas:
        texto = (f.prompt_imagen or "").lower()
        f.marcada_revisor = any(t for t in bloqueo if t and t in texto)
    db.flush()


def aprobar_lista(db, proyecto_id: int, version: int) -> dict[str, Any]:
    """Congela la lista si ninguna fila esta marcada por el Revisor."""
    lista = db.query(ListaPrompts).filter_by(proyecto_id=proyecto_id, version=version).first()
    if lista is None:
        raise ValueError("Lista no encontrada.")
    _marcar_revisor(db, lista)
    filas = db.query(ListaFila).filter_by(lista_id=lista.id).all()
    marcadas = [f for f in filas if f.marcada_revisor]
    if marcadas:
        raise ValueError("La lista tiene filas marcadas por el Revisor de Originalidad.")
    lista.congelada_en = _ahora()
    proyecto = db.get(Proyecto, proyecto_id)
    _guardar_lista_json(proyecto, lista, filas)
    db.flush()
    _avanzar_paso(db, proyecto, 4)
    db.commit()
    return {"lista": {"id": lista.id, "version": version, "congelada": True}}


_EDITABLES = ("que_pasa", "prompt_imagen", "segundo_a_segundo", "empieza_desde", "sonido_texto", "costo")


def editar_fila(db, proyecto_id: int, fila_id: int, cambios: dict[str, Any]) -> dict[str, Any]:
    """Edita celdas de la lista. Si la lista esta congelada, crea version nueva."""
    _lista, fila = _fila_activa_editable(db, proyecto_id, fila_id)
    for campo, valor in cambios.items():
        if campo in _EDITABLES:
            setattr(fila, campo, valor)
    fila.actualizado_en = _ahora()
    db.flush()
    _refrescar_lista_json(db, proyecto_id)
    db.commit()
    return _fila_salida(fila)


def agregar_fila(db, proyecto_id: int, cambios: dict[str, Any] | None = None) -> dict[str, Any]:
    """Agrega una fila al final de la lista (version nueva si estaba congelada)."""
    lista = _lista_activa(db, proyecto_id)
    if lista is None:
        raise ValueError("No hay lista.")
    if lista.congelada_en is not None:
        lista = _copiar_version_siguiente(db, lista, proyecto_id)
    ultimo = db.query(ListaFila).filter_by(lista_id=lista.id).order_by(ListaFila.numero.desc()).first()
    numero = (ultimo.numero + 1) if ultimo else 1
    cambios = cambios or {}
    fila = ListaFila(
        lista_id=lista.id, numero=numero,
        que_pasa=cambios.get("que_pasa") or "[COMPLETAR: que pasa]",
        prompt_imagen=cambios.get("prompt_imagen") or "[COMPLETAR: prompt]",
        segundo_a_segundo=cambios.get("segundo_a_segundo") or "",
        empieza_desde=cambios.get("empieza_desde") or "ultimo_cuadro_anterior",
        sonido_texto=cambios.get("sonido_texto") or "",
        costo=float(cambios.get("costo") or 0.0), estado="pendiente",
    )
    db.add(fila)
    db.flush()
    _refrescar_lista_json(db, proyecto_id)
    db.commit()
    return _fila_salida(fila)


def eliminar_fila(db, proyecto_id: int, fila_id: int) -> dict[str, Any]:
    """Borra una fila y renumera la lista (version nueva si estaba congelada)."""
    lista, fila = _fila_activa_editable(db, proyecto_id, fila_id)
    db.delete(fila)
    db.flush()
    restantes = db.query(ListaFila).filter_by(lista_id=lista.id).order_by(ListaFila.numero).all()
    for i, f in enumerate(restantes, 1):
        f.numero = i
        f.actualizado_en = _ahora()
    db.flush()
    _refrescar_lista_json(db, proyecto_id)
    db.commit()
    return {"ok": True, "filas": len(restantes)}


def mover_fila(db, proyecto_id: int, fila_id: int, direccion: str) -> dict[str, Any]:
    """Sube o baja una fila intercambiando su numero con la vecina."""
    lista, fila = _fila_activa_editable(db, proyecto_id, fila_id)
    delta = -1 if direccion == "subir" else 1
    vecina = db.query(ListaFila).filter_by(lista_id=lista.id, numero=fila.numero + delta).first()
    if vecina is not None:
        fila.numero, vecina.numero = vecina.numero, fila.numero
        fila.actualizado_en = _ahora()
        vecina.actualizado_en = _ahora()
    db.flush()
    _refrescar_lista_json(db, proyecto_id)
    db.commit()
    return _fila_salida(fila)


def rehacer_fila(db, proyecto_id: int, fila_id: int) -> dict[str, Any]:
    """Pide otra version de la fila: regenera que_pasa/prompt (simulado)."""
    _lista, fila = _fila_activa_editable(db, proyecto_id, fila_id)
    proyecto = db.get(Proyecto, proyecto_id)
    personaje = db.query(Personaje).filter_by(marca_id=proyecto.marca_id).first() if proyecto else None
    ficha = _ficha_personaje(personaje)
    if "version revisada" not in (fila.que_pasa or ""):
        fila.que_pasa = (fila.que_pasa.rstrip(". ") + " (version revisada).")
    fila.prompt_imagen = (
        f"Toma {fila.numero}: {fila.que_pasa} "
        f"Encuadre: {_ENCUADRES[(fila.numero - 1) % len(_ENCUADRES)]}. "
        f"Personaje segun la Ficha ({ficha}). No describir rasgos."
    )
    fila.actualizado_en = _ahora()
    db.flush()
    _refrescar_lista_json(db, proyecto_id)
    db.commit()
    return _fila_salida(fila)


def _fila_anterior_aprobada(db, lista: ListaPrompts, numero: int) -> bool:
    if numero == 1:
        return True
    filas = db.query(ListaFila).filter_by(lista_id=lista.id, numero=numero - 1).first()
    return filas is not None and filas.estado == "aprobado"


def generar_parte(db, proyecto_id: int, numero: int, aprobado_gasto: bool = False) -> dict[str, Any]:
    """Genera UNA parte (imagen + validacion + continuidad). Solo en orden."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    lista = db.query(ListaPrompts).filter_by(proyecto_id=proyecto_id).order_by(
        ListaPrompts.version.desc()
    ).first()
    if lista is None or lista.congelada_en is None:
        raise ValueError("La lista no esta aprobada.")
    fila = db.query(ListaFila).filter_by(lista_id=lista.id, numero=numero).first()
    if fila is None:
        raise ValueError("Parte no encontrada.")
    if not _fila_anterior_aprobada(db, lista, numero):
        raise ValueError("La parte anterior debe estar aprobada primero.")
    if fila.costo > 0 and not aprobado_gasto:
        raise ValueError("Esta parte gasta. Confirma antes de generarla.")

    # P19: Probar de nuevo tiene maximo N intentos; al llegar, escala (rechazado).
    max_intentos = int(getattr(get_config().settings, "max_reintentos", 3) or 3)
    if fila.intentos >= max_intentos:
        fila.estado = "rechazado"
        fila.actualizado_en = _ahora()
        db.flush()
        _refrescar_lista_json(db, proyecto_id)
        db.commit()
        raise ValueError(
            f"Llegaste al maximo de intentos ({max_intentos}). "
            "La parte quedo rechazada para revision humana."
        )

    # Reutiliza el flujo de Produccion (P08): imagen + puntaje + continuidad.
    prod = Produccion(db)
    personaje = db.query(Personaje).filter_by(marca_id=proyecto.marca_id).first()
    ancla = _archivo_ancla(db, proyecto.marca_id)
    referencias = [r for r in (ancla,) if r][:4]

    # Imagen de la parte anterior (ultimo cuadro) como referencia de continuidad.
    anterior = db.query(ListaFila).filter_by(lista_id=lista.id, numero=numero - 1).first()
    if anterior and anterior.resultado_ruta and len(referencias) < 4:
        referencias.append(anterior.resultado_ruta)

    from ..adaptadores.base import exito
    from ..adaptadores.cadena import get_cadena

    r = get_cadena("imagen").ejecutar(
        instrucciones=fila.prompt_imagen, referencias=referencias, tamano=(1024, 1024)
    )
    if not r.ok or not r.datos.get("ruta"):
        raise ValueError("No pude generar la imagen.")

    resultado_ruta = r.datos["ruta"]
    puntajes, continuidad, detalle = _puntuar(db, resultado_ruta, personaje,
                                              anterior.resultado_ruta if anterior else "")

    fila.resultado_ruta = resultado_ruta
    fila.puntajes = puntajes
    fila.continuidad = continuidad
    fila.continuidad_detalle = detalle or {}
    fila.intentos += 1
    fila.estado = "pendiente"  # se aprueba a mano despues.
    fila.actualizado_en = _ahora()
    db.flush()
    _refrescar_lista_json(db, proyecto_id)
    _guardar_estado_proyecto(
        proyecto, _paso_actual(db, proyecto).paso, f"Parte {numero} generada (intento {fila.intentos})."
    )
    db.commit()
    return _fila_salida(fila)


def _archivo_ancla(db, marca_id: int) -> str:
    from ..servicios.boveda import archivo_ancla

    return str(archivo_ancla(marca_id) or "")


def _puntuar(db, ruta: str, personaje: Optional[Personaje], anterior: str) -> tuple[dict, Optional[float], Optional[dict]]:
    from ..adaptadores.cadena import get_cadena

    if personaje is None:
        return {}, None, None
    r = get_cadena("vision").ejecutar(imagen=ruta, ficha=personaje, imagen_anterior=anterior)
    if not r.ok:
        return {}, None, None
    puntajes = {k: float(v) for k, v in (r.datos.get("puntajes") or {}).items()
                if isinstance(v, (int, float))}
    cont = r.datos.get("continuidad")
    detalle = r.datos.get("continuidad_detalle")
    return puntajes, (float(cont) if cont is not None else None), detalle if isinstance(detalle, dict) else None


def aprobar_parte(db, proyecto_id: int, numero: int) -> dict[str, Any]:
    """Aprueba la parte: solo pasa a la siguiente si la anterior esta aprobada."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    lista = db.query(ListaPrompts).filter_by(proyecto_id=proyecto_id).order_by(
        ListaPrompts.version.desc()
    ).first()
    if lista is None:
        raise ValueError("No hay lista.")
    fila = db.query(ListaFila).filter_by(lista_id=lista.id, numero=numero).first()
    if fila is None:
        raise ValueError("Parte no encontrada.")
    if not fila.resultado_ruta:
        raise ValueError("Primero genera la parte.")
    if not _fila_anterior_aprobada(db, lista, numero):
        raise ValueError("La parte anterior debe estar aprobada primero.")
    fila.estado = "aprobado"
    fila.actualizado_en = _ahora()
    proyecto.actualizado_en = _ahora()
    db.flush()
    todas = db.query(ListaFila).filter_by(lista_id=lista.id).all()
    destino = 8 if todas and all(f.estado == "aprobado" for f in todas) else max(_paso_actual(db, proyecto).paso, 4)
    _guardar_estado_proyecto(proyecto, destino, f"Parte {numero} aprobada.")
    _refrescar_lista_json(db, proyecto_id)
    if destino == 8:
        _avanzar_paso(db, proyecto, 8)
    db.commit()
    return _fila_salida(fila)


def aprobar_baratas(db, proyecto_id: int) -> dict[str, Any]:
    """Aprueba SOLO las partes de costo 0, nunca las de pago (P19)."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    lista = db.query(ListaPrompts).filter_by(proyecto_id=proyecto_id).order_by(
        ListaPrompts.version.desc()
    ).first()
    if lista is None:
        raise ValueError("No hay lista.")
    filas = db.query(ListaFila).filter_by(lista_id=lista.id).order_by(ListaFila.numero).all()
    aprobadas = 0
    for f in filas:
        if f.costo <= 0 and f.resultado_ruta and f.estado != "aprobado":
            f.estado = "aprobado"
            f.actualizado_en = _ahora()
            aprobadas += 1
    db.flush()
    _refrescar_lista_json(db, proyecto_id)
    if filas and all(f.estado == "aprobado" for f in filas):
        _avanzar_paso(db, proyecto, 8)
    db.commit()
    return {"aprobadas": aprobadas}


def pausar(db, proyecto_id: int) -> dict[str, Any]:
    """Guarda donde quedo (paso actual) en el proyecto."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    paso = _paso_actual(db, proyecto)
    proyecto.estado = "en_produccion"
    proyecto.actualizado_en = _ahora()
    _guardar_estado_proyecto(proyecto, paso.paso, "Pausado.")
    db.commit()
    return {"paso": paso.paso, "estado": "pausado"}


def reanudar(db, proyecto_id: int) -> dict[str, Any]:
    """Vuelve exacto al paso donde quedo."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    paso = _paso_actual(db, proyecto)
    if paso.estado != "aprobado":
        paso.estado = "en_curso"
    proyecto.estado = "en_produccion"
    proyecto.actualizado_en = _ahora()
    _guardar_estado_proyecto(proyecto, paso.paso, "Reanudado.")
    db.commit()
    return {"paso": paso.paso, "estado": "en_curso"}


def retroceder(db, proyecto_id: int, paso_destino: int) -> dict[str, Any]:
    """Vuelve a una etapa anterior de la Guia (p. ej. Lista -> Plan)."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    paso = _paso_actual(db, proyecto)
    if paso_destino < 1 or paso_destino >= paso.paso:
        raise ValueError("Solo puedes volver a una etapa anterior.")
    paso.paso = paso_destino
    paso.estado = "en_curso"
    paso.actualizado_en = _ahora()
    proyecto.actualizado_en = _ahora()
    _guardar_estado_proyecto(proyecto, paso_destino, f"Vuelve al paso {paso_destino} de la guia.")
    db.commit()
    return {"paso": paso_destino, "estado": "en_curso"}


def _srt_tiempo(segundos: float) -> str:
    total = max(0, int(segundos))
    h, resto = divmod(total, 3600)
    m, s = divmod(resto, 60)
    return f"{h:02d}:{m:02d}:{s:02d},000"


def paquete(db, proyecto_id: int) -> dict[str, Any]:
    """Paso final: arma 09_paquete y marca el proyecto exportado.

    Exige la lista aprobada y TODAS las partes aprobadas: sin eso no exporta.
    Arma titulo, descripcion, etiquetas, subtitulos (.srt), copias de los
    resultados aprobados, procedencia.md y la nota de contenido hecho con IA.
    """
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    lista = _lista_activa(db, proyecto_id)
    if lista is None or lista.congelada_en is None:
        raise ValueError("Primero aprueba la lista de prompts.")
    filas = (
        db.query(ListaFila).filter_by(lista_id=lista.id).order_by(ListaFila.numero).all()
    )
    if not filas:
        raise ValueError("La lista no tiene partes.")
    pendientes = [f.numero for f in filas if f.estado != "aprobado"]
    if pendientes:
        raise ValueError(
            "No se puede armar el paquete: faltan partes aprobadas "
            f"({', '.join(str(n) for n in pendientes)})."
        )

    paquete_dir = Path(proyecto.carpeta_ruta) / "09_paquete"
    paquete_dir.mkdir(parents=True, exist_ok=True)

    paso_datos = dict(_paso_actual(db, proyecto).datos or {})
    descripcion = "\n".join(
        [str(x) for x in (paso_datos.get("resumen") or [])]
        or [proyecto.idea or proyecto.nombre]
    )
    (paquete_dir / "titulo.txt").write_text(f"{proyecto.nombre}\n", encoding="utf-8")
    (paquete_dir / "descripcion.txt").write_text(descripcion + "\n", encoding="utf-8")
    (paquete_dir / "etiquetas.txt").write_text(
        ", ".join(proyecto.plataformas or []) + "\n", encoding="utf-8"
    )

    # Copias de los resultados aprobados + subtitulos .srt (3 s por parte).
    bloques_srt: list[str] = []
    for f in filas:
        origen = Path(f.resultado_ruta) if f.resultado_ruta else None
        if origen is not None and origen.exists():
            destino = paquete_dir / f"parte_{f.numero:02d}{origen.suffix or '.png'}"
            try:
                shutil.copy2(origen, destino)
            except OSError:
                pass
        texto_sub = (f.segundo_a_segundo or f.sonido_texto or f.que_pasa or "").strip()
        if texto_sub and texto_sub != "[COMPLETAR: voz]":
            inicio = (f.numero - 1) * 3.0
            bloques_srt.append(
                f"{f.numero}\n{_srt_tiempo(inicio)} --> {_srt_tiempo(inicio + 3.0)}\n{texto_sub}\n"
            )
    if bloques_srt:
        (paquete_dir / "subtitulos.srt").write_text(
            "\n".join(bloques_srt) + "\n", encoding="utf-8"
        )

    # procedencia.md + nota de contenido hecho con IA.
    (paquete_dir / "procedencia.md").write_text(
        "# Procedencia\n\n" + "\n".join(
            f"- Parte {f.numero}: {f.prompt_imagen[:80]}"
            for f in filas
        ) + "\n", encoding="utf-8",
    )
    (paquete_dir / "NOTA_IA.txt").write_text(
        "Contenido hecho con IA (aviso obligatorio en redes).\n", encoding="utf-8"
    )
    proyecto.estado = "exportado"
    proyecto.actualizado_en = _ahora()
    db.flush()
    _avanzar_paso(db, proyecto, 8)
    db.commit()
    return {"estado": "exportado", "ruta": str(paquete_dir), "partes": len(filas)}
