"""Originalidad (P16): filtro de entrada, Revisor y procedencia.

Reglas P00: no prometer que "no habra copia" (solo se reduce el riesgo); no
descargar logos ni obras reales; no gastar dinero real (modo simulado). El
Revisor es un agente INDEPENDIENTE: no genera contenido, solo revisa.

En modo simulado el Revisor usa:
- `lista_bloqueo` (terminos) para pedidos y textos.
- `dataset/originalidad/` para imagenes: las que tienen la marca de agua
  "LOGO-DEMO" (bloque rojo) se marcan como posible logo/marca.
- `dataset/originalidad/esloganes.json` para frases hechas de ejemplo.

El Revisor real (vision) se conecta el dia de construir; aqui queda la
estructura y la calibracion documentada.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT
from ..idiomas import t
from ..models import ListaBloqueo, ListaPermitida, Procedencia, RevisionOriginalidad

# Marca de agua de ejemplo usada en dataset/originalidad/con_logo/.
_LOGO_MARCA = (240, 60, 60)  # rojo intenso
_LOGO_TOLERANCIA = 25


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dataset_originalidad() -> Path:
    return PROJECT_ROOT / "dataset" / "originalidad"


def _leer_esloganes() -> list[str]:
    """Frases hechas de ejemplo para detectar eslogans copiados (simulado)."""
    ruta = _dataset_originalidad() / "esloganes.json"
    if not ruta.exists():
        return []
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        if isinstance(datos, list):
            return [str(x).lower() for x in datos]
    except Exception:
        return []
    return []


# ------------------------------------------------------------------ filtro
def terminos_bloqueo(db: Any) -> list[str]:
    return [str(x.termino).strip().lower() for x in db.query(ListaBloqueo).all() if x.termino.strip()]


def _terminos_permitidos(db: Any, marca_id: int) -> list[str]:
    return [
        str(x.termino).strip().lower()
        for x in db.query(ListaPermitida).filter(ListaPermitida.marca_id == marca_id).all()
        if x.termino.strip()
    ]


def revisar_entrada(
    db: Any,
    *,
    instrucciones: str = "",
    referencias: list[str] | None = None,
    idioma: str = "es",
) -> tuple[bool, str]:
    """Filtro de entrada (P16 Parte 2): ANTES de llamar a una IA.

    Revisa las instrucciones y los nombres de referencias contra la
    `lista_bloqueo`. Si hay coincidencia devuelve (False, mensaje_fijo); el
    llamador NO debe invocar a la IA ni gastar.
    """
    texto = f"{instrucciones or ''} {' '.join(referencias or [])}".lower()
    bloqueo = terminos_bloqueo(db)
    for termino in bloqueo:
        if termino and termino in texto:
            return False, t("filtro_bloqueado", idioma)
    return True, ""


def _pedido_nombra_tercero(texto: str, bloqueo: list[str], permitidos: list[str]) -> bool:
    texto = (texto or "").lower()
    for termino in bloqueo:
        if not termino or termino in permitidos:
            continue
        if termino in texto:
            return True
    return False


def anonimizar_contactos(texto: str) -> str:
    """Quita datos de contacto de un texto antes de enviarlo a una IA (P16).

    Regla: los comentarios de terceros van a una IA externa solo como texto,
    sin nombre ni contacto (email, telefono, cedula, usuario).
    """
    import re

    if not texto:
        return texto
    limpio = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[correo]", texto)
    limpio = re.sub(r"(?:\+?\d[\d\s\-()]{7,}\d)", "[telefono]", limpio)
    # Cedula ecuatoriana (10 digitos) y similares largos.
    limpio = re.sub(r"\b\d{9,13}\b", "[numero]", limpio)
    return limpio


# ------------------------------------------------------------------ revisor
def _detectar_logo_imagen(ruta: str) -> Optional[dict[str, Any]]:
    """Deteccion SIMULADA de logo: busca el bloque rojo "LOGO-DEMO".

    En modo simulado las imagenes de `dataset/originalidad/con_logo/` llevan
    un bloque rojo en la esquina. Esto NO es vision real: es un marcador de
    prueba para poder calibrar y probar el flujo sin gastar. El Revisor real
    usara vision (ver docs_internas/calibracion_originalidad.md).
    """
    ruta_p = Path(ruta)
    if not ruta_p.exists():
        return None
    try:
        from PIL import Image

        img = Image.open(ruta_p).convert("RGB")
    except Exception:
        return None
    # Escanea la esquina superior izquierda (donde se pone el logo de ejemplo).
    w, h = img.size
    zona = img.crop((0, 0, max(1, w // 3), max(1, h // 6)))
    px = zona.load()
    ancho_z, alto_z = zona.size
    puntos = 0
    total = ancho_z * alto_z
    for y in range(0, alto_z, 4):
        for x in range(0, ancho_z, 4):
            r, g, b = px[x, y]
            if (
                abs(r - _LOGO_MARCA[0]) < _LOGO_TOLERANCIA
                and abs(g - _LOGO_MARCA[1]) < _LOGO_TOLERANCIA
                and abs(b - _LOGO_MARCA[2]) < _LOGO_TOLERANCIA
            ):
                puntos += 1
    if total and puntos / max(1, total // 16) > 0.05:
        return {
            "tipo": "logo_marca",
            "motivo": "logo_marca",
            "zona": [0, 0, w // 3, h // 6],
        }
    return None


def revisar_pieza(
    db: Any,
    pieza: Any,
    *,
    texto: str = "",
    instrucciones: str = "",
    idioma: str = "es",
) -> dict[str, Any]:
    """Revisa una pieza (o un texto) y guarda el resultado en la tabla.

    Devuelve el resultado (aprobado / revisar / bloqueado) con hallazgos.
    """
    marca_id = pieza.marca_id
    bloqueo = terminos_bloqueo(db)
    permitidos = _terminos_permitidos(db, marca_id)
    hallazgos: list[dict[str, Any]] = []

    # 1) Texto / instrucciones: terceros y esloganes.
    cuerpo = (texto or "") + " " + (instrucciones or "")
    if _pedido_nombra_tercero(cuerpo, bloqueo, permitidos):
        hallazgos.append({"tipo": "tercero", "motivo": "filtro_bloqueado", "zona": None})

    for frase in _leer_esloganes():
        if frase and frase in cuerpo.lower():
            hallazgos.append({"tipo": "eslogan", "motivo": "eslogan_copiado", "zona": None})
            break

    # 2) Imagen: logo/marca (deteccion simulada).
    ruta = pieza.ruta if getattr(pieza, "ruta", "") else ""
    if ruta:
        logo = _detectar_logo_imagen(ruta)
        if logo is not None:
            hallazgos.append(logo)

    # 3) Clasificar.
    if not hallazgos:
        resultado = "aprobado"
    else:
        # Bloqueado: tercero claro (marca/personaje) o logo de marca de
        # terceros. El eslogan posible es `revisar` (el humano decide).
        bloqueantes = {h["tipo"] for h in hallazgos}
        if "tercero" in bloqueantes or "logo_marca" in bloqueantes:
            resultado = "bloqueado"
        else:
            resultado = "revisar"

    revision = RevisionOriginalidad(
        pieza_id=pieza.id,
        marca_id=marca_id,
        resultado=resultado,
        hallazgos=hallazgos,
        fecha=datetime.now(timezone.utc),
    )
    db.add(revision)
    db.commit()
    db.refresh(revision)
    return _revision_salida(revision)


def _revision_salida(r: RevisionOriginalidad) -> dict[str, Any]:
    return {
        "id": r.id,
        "pieza_id": r.pieza_id,
        "resultado": r.resultado,
        "hallazgos": r.hallazgos or [],
        "fecha": r.fecha.isoformat() if r.fecha else _ahora_iso(),
        "decision_humana": r.decision_humana,
        "razon": r.razon,
    }


def decidir_revision(db: Any, revision_id: int, decision: str, razon: str = "") -> Optional[dict[str, Any]]:
    """El usuario marca "Corregir" o "Es falso aviso, seguir" (P16)."""
    revision = db.get(RevisionOriginalidad, revision_id)
    if revision is None:
        return None
    if decision not in ("corregir", "seguir"):
        return None
    revision.decision_humana = decision
    revision.razon = razon
    db.commit()
    db.refresh(revision)
    return _revision_salida(revision)


# ------------------------------------------------------------------ procedencia
def _huella(ruta: str) -> str:
    ruta_p = Path(ruta) if ruta else None
    if ruta_p is None or not ruta_p.exists() or not ruta_p.is_file():
        return ""
    try:
        return hashlib.sha256(ruta_p.read_bytes()).hexdigest()
    except Exception:
        return ""


def registrar_procedencia(
    db: Any,
    pieza: Any,
    *,
    tipo: str = "",
    proveedor: str = "",
    modelo: str = "",
    instrucciones: str = "",
    referencias: list[str] | None = None,
    permiso_referencias: bool = False,
    licencia: str = "",
    resultado_revisor: str = "",
    nota: str = "",
) -> Procedencia:
    """Crea la ficha de procedencia de una pieza (P16 Parte 4)."""
    proc = Procedencia(
        pieza_id=pieza.id,
        marca_id=pieza.marca_id,
        tipo=tipo or (pieza.tipo if getattr(pieza, "tipo", "") else ""),
        proveedor=proveedor,
        modelo=modelo,
        instrucciones=instrucciones,
        referencias=referencias or [],
        permiso_referencias=permiso_referencias,
        licencia=licencia,
        huella=_huella(getattr(pieza, "ruta", "") or ""),
        resultado_revisor=resultado_revisor,
        nota=nota,
    )
    db.add(proc)
    db.commit()
    db.refresh(proc)
    return proc


def leer_procedencia(db: Any, pieza_id: int) -> Optional[dict[str, Any]]:
    proc = (
        db.query(Procedencia)
        .filter(Procedencia.pieza_id == pieza_id)
        .order_by(Procedencia.id.desc())
        .first()
    )
    if proc is None:
        return None
    return {
        "id": proc.id,
        "pieza_id": proc.pieza_id,
        "marca_id": proc.marca_id,
        "tipo": proc.tipo,
        "proveedor": proc.proveedor,
        "modelo": proc.modelo,
        "fecha": proc.fecha.isoformat() if proc.fecha else _ahora_iso(),
        "instrucciones": proc.instrucciones,
        "referencias": proc.referencias or [],
        "permiso_referencias": proc.permiso_referencias,
        "licencia": proc.licencia,
        "huella": proc.huella,
        "resultado_revisor": proc.resultado_revisor,
        "decision_humana": proc.decision_humana,
        "nota": proc.nota,
    }


def procedencia_a_markdown(proc: dict[str, Any]) -> str:
    """Version legible de la procedencia para el paquete exportado (P16)."""
    lineas = [
        "# Procedencia de la pieza",
        "",
        f"- Pieza: {proc['pieza_id']}",
        f"- Marca: {proc['marca_id']}",
        f"- Tipo: {proc['tipo']}",
        f"- Proveedor: {proc['proveedor'] or 'propio/cliente'}",
        f"- Modelo: {proc['modelo'] or 'n/a'}",
        f"- Fecha: {proc['fecha']}",
        f"- Instrucciones: {proc['instrucciones'] or 'n/a'}",
        f"- Referencias: {', '.join(proc['referencias'] or []) or 'ninguna'}",
        f"- Permiso de referencias: {'si' if proc['permiso_referencias'] else 'no'}",
        f"- Licencia: {proc['licencia'] or 'propia/cliente'}",
        f"- Huella SHA-256: {proc['huella'] or 'n/a'}",
        f"- Resultado del Revisor: {proc['resultado_revisor'] or 'sin revisar'}",
        "",
        "Revision automatica. No reemplaza una revision legal.",
    ]
    return "\n".join(lineas)
