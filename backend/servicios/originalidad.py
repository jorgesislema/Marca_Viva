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
from ..models import (
    ListaBloqueo,
    ListaPermitida,
    Marca,
    MarcaReferencia,
    Procedencia,
    RevisionOriginalidad,
)

# Marca de agua de ejemplo usada en dataset/originalidad/con_logo/.
_LOGO_MARCA = (240, 60, 60)  # rojo intenso
_LOGO_TOLERANCIA = 25
# Umbral de cercania de color (distancia RGB euclidiana) para el Paso 5 de
# P16B: dos colores se consideran coincidentes si su distancia es <= este
# valor. Conservador y calibrable (ver docs_internas/calibracion_originalidad.md).
_UMBRAL_COLOR = 60.0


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


# ------------------------------------------------------------- Paso 5 (P16B)
def _hex_a_rgb(hexv: str) -> tuple[int, int, int]:
    """Convierte '#RRGGBB' (o '#RGB') a tupla RGB."""
    hexv = hexv.lstrip("#")
    if len(hexv) == 3:
        hexv = "".join(c * 2 for c in hexv)
    return (int(hexv[0:2], 16), int(hexv[2:4], 16), int(hexv[4:6], 16))


def _distancia_rgb(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    """Distancia euclidiana en espacio RGB (0..441)."""
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def _colores_de_paleta(paleta: Any) -> list[str]:
    """Extrae colores hex de la paleta de una marca (dict o lista)."""
    colores: list[str] = []

    def _agregar(v: Any) -> None:
        if isinstance(v, str) and v.startswith("#") and len(v) in (4, 7):
            if v not in colores:
                colores.append(v)

    if isinstance(paleta, dict):
        for clave, valor in paleta.items():
            if clave == "colores" and isinstance(valor, list):
                for v in valor:
                    _agregar(v)
            elif isinstance(valor, str):
                _agregar(valor)
            elif isinstance(valor, list):
                for v in valor:
                    _agregar(v)
    elif isinstance(paleta, list):
        for v in paleta:
            _agregar(v)
    return colores[:8]


def _colores_dominantes_imagen(ruta: str, n: int = 5) -> list[str]:
    """Colores dominantes de una imagen (paleta cuantizada a n)."""
    ruta_p = Path(ruta)
    if not ruta_p.exists():
        return []
    try:
        from PIL import Image

        img = Image.open(ruta_p).convert("RGB")
        img = img.resize((64, 64))
        img_q = img.quantize(colors=n, method=Image.MEDIANCUT)
        pal = img_q.getpalette()
        conteos = img_q.getcolors()
    except Exception:
        return []
    if not conteos or not pal:
        return []
    colores: list[str] = []
    for _, idx in sorted(conteos, reverse=True)[:n]:
        r, g, b = pal[idx * 3 : idx * 3 + 3]
        hexv = f"#{r:02x}{g:02x}{b:02x}"
        if hexv not in colores:
            colores.append(hexv)
    return colores


def _colores_cercanos(col_a: list[str], col_b: list[str], umbral: float) -> bool:
    """True si algun color de A esta cerca de alguno de B."""
    for ca in col_a:
        try:
            ra = _hex_a_rgb(ca)
        except Exception:
            continue
        for cb in col_b:
            try:
                rb = _hex_a_rgb(cb)
            except Exception:
                continue
            if _distancia_rgb(ra, rb) <= umbral:
                return True
    return False


def _coincidencia_marca_color(db: Any, colores: list[str], umbral: float) -> Optional[MarcaReferencia]:
    """Primera `marca_referencia` con un color cercano a la lista dada."""
    if not colores:
        return None
    refs = db.query(MarcaReferencia).filter(MarcaReferencia.colores.isnot(None)).all()
    for ref in refs:
        ref_colores = [c for c in (ref.colores or []) if isinstance(c, str)]
        if ref_colores and _colores_cercanos(colores, ref_colores, umbral):
            return ref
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

    # 2b) Paso 5 (P16B): colores dominantes de la pieza y paleta de la marca
    # contra `marca_referencia.colores`. Un color NO bloquea por si solo:
    # suma una coincidencia al conjunto y deja la revision en `revisar`.
    colores_a_probar: list[str] = _colores_dominantes_imagen(ruta) if ruta else []
    marca = db.get(Marca, marca_id) if marca_id else None
    if marca is not None and getattr(marca, "paleta", None):
        colores_a_probar += _colores_de_paleta(marca.paleta)
    ref_color = _coincidencia_marca_color(db, colores_a_probar, _UMBRAL_COLOR)
    if ref_color is not None:
        hallazgos.append({
            "tipo": "conjunto_color",
            "motivo": "paleta_parecida",
            "marca": ref_color.nombre,
            "zona": None,
        })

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
