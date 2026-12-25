"""Proyectos: tipo de trabajo y carpeta propia (P18).

Cada proyecto tiene un tipo (`video` | `secuencia_animacion` | `set_publicitario`)
y una carpeta con subcarpetas segun el tipo. El tipo NO se cambia despues de
crear; se duplica como otro tipo si la persona se equivoca. La carpeta vive en
`storage/proyectos/<marca>/<AAAA-MM-DD>_<nombre-limpio>/` (ignorada por git).
"""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT
from ..models import Marca, Pieza, Proyecto, PublicacionTexto

TIPOS_PROYECTO = ("video", "secuencia_animacion", "set_publicitario")

# Subcarpetas por tipo (se crean vacias con un LEEME.txt).
SUBCARPETAS: dict[str, list[str]] = {
    "video": [
        "00_brief", "01_referencias", "02_guion", "03_keyframes", "04_clips",
        "05_audio", "06_subtitulos", "07_revision", "08_final", "09_paquete",
        "procedencia",
    ],
    "secuencia_animacion": [
        "00_brief", "01_referencias", "02_guion", "03_keyframes", "04_animacion",
        "05_audio", "06_subtitulos", "07_revision", "08_final", "09_paquete",
        "procedencia",
    ],
    "set_publicitario": [
        "00_brief", "01_referencias", "02_textos", "03_imagenes",
        "07_revision", "08_final", "09_paquete", "procedencia",
    ],
}

_QUE_VA: dict[str, str] = {
    "00_brief": "Idea, objetivo, plataformas.",
    "01_referencias": "Ancla, vistas canonicas, archivos subidos con permiso.",
    "02_guion": "Tomas y texto segundo a segundo.",
    "02_textos": "Copys A/B y hashtags.",
    "03_keyframes": "Keyframes por toma.",
    "03_imagenes": "Imagenes por formato (1x1, 9x16, 16x9).",
    "04_clips": "Clips de video IA.",
    "04_animacion": "Clips ffmpeg (zoom, paneo, transiciones).",
    "05_audio": "Voz en off.",
    "06_subtitulos": "Subtitulos .srt.",
    "07_revision": "Originalidad y consistencia.",
    "08_final": "Archivos finales.",
    "09_paquete": "Listo para subir.",
    "procedencia": "Fichas de procedencia (P16).",
}

_LEEME = "Va aqui: "


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _raiz_proyectos() -> Path:
    return PROJECT_ROOT / "storage" / "proyectos"


def nombre_limpio(nombre: str) -> str:
    """Nombre valido en Windows: sin acentos ni simbolos, solo [a-z0-9-]."""
    n = unicodedata.normalize("NFKD", nombre or "")
    n = "".join(c for c in n if not unicodedata.combining(c))
    n = n.lower()
    n = re.sub(r"[^a-z0-9]+", "-", n).strip("-")
    return n[:60] or "proyecto"


def _carpeta_unica(base: Path, fecha: str, limpio: str) -> Path:
    """Devuelve la ruta sin sobrescribir: si existe, agrega -2, -3."""
    carpeta = base / f"{fecha}_{limpio}"
    n = 2
    while carpeta.exists():
        carpeta = base / f"{fecha}_{limpio}-{n}"
        n += 1
    return carpeta


def _crear_subcarpetas(carpeta: Path, tipo: str) -> None:
    for sub in SUBCARPETAS.get(tipo, []):
        d = carpeta / sub
        d.mkdir(parents=True, exist_ok=True)
        leeme = d / "LEEME.txt"
        if not leeme.exists():
            leeme.write_text(_LEEME + _QUE_VA.get(sub, ""), encoding="utf-8")
        # P18: en set_publicitario, 03_imagenes lleva 1x1 / 9x16 / 16x9.
        if sub == "03_imagenes":
            for formato in ("1x1", "9x16", "16x9"):
                fd = d / formato
                fd.mkdir(parents=True, exist_ok=True)
                fleeme = fd / "LEEME.txt"
                if not fleeme.exists():
                    fleeme.write_text(_LEEME + f"Imagenes {formato}.", encoding="utf-8")


def _escribir_proyecto_json(proyecto: Proyecto, ruta: Path) -> None:
    datos = {
        "tipo": proyecto.tipo,
        "marca_id": proyecto.marca_id,
        "nombre": proyecto.nombre,
        "fecha": proyecto.creado_en.strftime("%Y-%m-%d") if proyecto.creado_en else "",
        "estado": proyecto.estado,
        "plataformas": list(proyecto.plataformas or []),
        "cantidad": proyecto.cantidad,
        "formato": getattr(proyecto, "formato", "") or "",
    }
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _escribir_estado_md(proyecto: Proyecto, ruta: Path, extra: str = "") -> None:
    ruta.write_text(
        "# ESTADO_PROYECTO.md\n\n"
        f"- Proyecto: {proyecto.nombre} ({proyecto.tipo})\n"
        f"- Marca: {proyecto.marca_id}\n"
        f"- Estado: {proyecto.estado}\n"
        f"- Siguiente paso: {extra or 'por definir'}\n"
        f"- Gasto: {proyecto.gasto_dinero} USD / {proyecto.gasto_creditos} creditos\n",
        encoding="utf-8",
    )


def _migrar_importado(db: Any, marca_id: int, proyecto: Proyecto) -> dict[str, int]:
    """Asocia lo preexistente (piezas/publicaciones sin proyecto) al proyecto.

    P18: las producciones, piezas y publicaciones que ya existian antes de P18
    se asocian a un proyecto "Importado" (no se pierde nada).
    """
    piezas = db.query(Pieza).filter(Pieza.marca_id == marca_id, Pieza.proyecto_id.is_(None)).all()
    pubs = db.query(PublicacionTexto).filter(
        PublicacionTexto.marca_id == marca_id, PublicacionTexto.proyecto_id.is_(None)
    ).all()
    for p in piezas:
        p.proyecto_id = proyecto.id
    for p in pubs:
        p.proyecto_id = proyecto.id
    return {"piezas": len(piezas), "publicaciones": len(pubs)}


def asegurar_importado(db: Any, marca_id: int) -> Proyecto | None:
    """Migra lo preexistente a un proyecto "Importado" (P18).

    Se crea solo si hay piezas o publicaciones sin `proyecto_id`. Tipo: `video`
    si alguna pieza de video uso IA, si no `secuencia_animacion`.
    """
    hay_piezas = db.query(Pieza).filter(
        Pieza.marca_id == marca_id, Pieza.proyecto_id.is_(None)
    ).count()
    hay_pubs = db.query(PublicacionTexto).filter(
        PublicacionTexto.marca_id == marca_id, PublicacionTexto.proyecto_id.is_(None)
    ).count()
    if not hay_piezas and not hay_pubs:
        return None

    existente = db.query(Proyecto).filter(
        Proyecto.marca_id == marca_id, Proyecto.nombre == "Importado"
    ).first()
    if existente is not None:
        _migrar_importado(db, marca_id, existente)
        db.commit()
        return existente

    uso_ia = db.query(Pieza).filter(
        Pieza.marca_id == marca_id, Pieza.tipo == "video",
        Pieza.detalle.isnot(None),
    ).all()
    tipo = "video" if any((p.detalle or {}).get("modo") == "ia" for p in uso_ia) else "secuencia_animacion"
    proyecto = crear_proyecto(
        db, marca_id, nombre="Importado", tipo=tipo,
        plataformas=[], cantidad=0, idea="Proyecto creado al migrar lo existente.",
    )
    _migrar_importado(db, marca_id, proyecto)
    db.commit()
    return proyecto


def crear_proyecto(
    db: Any,
    marca_id: int,
    *,
    nombre: str,
    tipo: str,
    plataformas: list[str] | None = None,
    cantidad: int = 6,
    formato: str = "",
    idea: str = "",
    brief_id: int | None = None,
) -> Proyecto:
    """Crea la carpeta del proyecto y el registro. Sin gasto real."""
    if tipo not in TIPOS_PROYECTO:
        raise ValueError(f"Tipo de proyecto invalido: {tipo}")
    marca = db.get(Marca, marca_id)
    if marca is None:
        raise ValueError("Marca no encontrada.")
    if not (nombre or "").strip():
        raise ValueError("Falta el nombre del proyecto.")

    limpio = nombre_limpio(nombre)
    fecha = _ahora().strftime("%Y-%m-%d")
    base = _raiz_proyectos() / str(marca_id)
    base.mkdir(parents=True, exist_ok=True)
    # La ruta debe quedar DENTRO de storage/proyectos/ (sin .. ni absolutas).
    carpeta = _carpeta_unica(base, fecha, limpio).resolve()
    raiz = base.resolve()
    if not str(carpeta).startswith(str(raiz)):
        raise ValueError("La ruta del proyecto quedo fuera de storage/proyectos/.")
    try:
        _crear_subcarpetas(carpeta, tipo)
    except OSError as exc:
        raise ValueError(f"No pude crear la carpeta. Revisa el espacio del disco. ({exc})") from exc

    proyecto = Proyecto(
        marca_id=marca_id, nombre=nombre.strip(), nombre_limpio=limpio,
        tipo=tipo, estado="borrador", carpeta_ruta=str(carpeta),
        plataformas=plataformas or [], cantidad=cantidad, formato=formato, idea=idea,
        brief_id=brief_id, creado_en=_ahora(), actualizado_en=_ahora(),
    )
    db.add(proyecto)
    db.flush()
    _escribir_proyecto_json(proyecto, carpeta / "proyecto.json")
    _escribir_estado_md(proyecto, carpeta / "ESTADO_PROYECTO.md")
    db.commit()
    db.refresh(proyecto)
    return proyecto


def listar_proyectos(db: Any, marca_id: int, estado: str = "", tipo: str = "") -> list[Proyecto]:
    q = db.query(Proyecto).filter(Proyecto.marca_id == marca_id)
    if estado:
        q = q.filter(Proyecto.estado == estado)
    else:
        # Sin filtro: los borrados (en papelera) no aparecen como proyectos.
        q = q.filter(Proyecto.estado != "borrado")
    if tipo:
        q = q.filter(Proyecto.tipo == tipo)
    return list(q.order_by(Proyecto.creado_en.desc()).all())


def obtener_proyecto(db: Any, proyecto_id: int) -> Optional[Proyecto]:
    return db.get(Proyecto, proyecto_id)


def duplicar_proyecto(db: Any, proyecto_id: int, tipo_nuevo: str) -> Proyecto:
    """Copia brief y referencias a un proyecto nuevo (otro tipo)."""
    origen = db.get(Proyecto, proyecto_id)
    if origen is None:
        raise ValueError("Proyecto no encontrado.")
    nuevo = crear_proyecto(
        db, origen.marca_id, nombre=f"{origen.nombre} (copia)", tipo=tipo_nuevo,
        plataformas=origen.plataformas, cantidad=origen.cantidad,
        formato=getattr(origen, "formato", "") or "",
        idea=origen.idea, brief_id=origen.brief_id,
    )
    # Copia los archivos del brief y las referencias (no los resultados).
    carpeta_origen = Path(origen.carpeta_ruta)
    carpeta_nueva = Path(nuevo.carpeta_ruta)
    for sub in ("00_brief", "01_referencias"):
        src = carpeta_origen / sub
        if src.is_dir():
            try:
                shutil.copytree(src, carpeta_nueva / sub, dirs_exist_ok=True)
            except OSError:
                pass
    return nuevo


def archivar_proyecto(db: Any, proyecto_id: int) -> bool:
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        return False
    proyecto.estado = "archivado"
    proyecto.actualizado_en = _ahora()
    _escribir_estado_md(proyecto, Path(proyecto.carpeta_ruta) / "ESTADO_PROYECTO.md", "archivado")
    db.commit()
    return True


def borrar_proyecto(db: Any, proyecto_id: int, nombre: str = "") -> bool:
    """Mueve la carpeta a storage/papelera/ por 30 dias (se puede deshacer).

    Exige escribir el nombre del proyecto: sin nombre correcto no borra (P18).
    """
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        return False
    if not nombre or nombre.strip() != proyecto.nombre:
        raise ValueError("Esto borra el proyecto. Escribe su nombre para confirmar.")
    carpeta = Path(proyecto.carpeta_ruta)
    papelera = PROJECT_ROOT / "storage" / "papelera"
    papelera.mkdir(parents=True, exist_ok=True)
    destino = papelera / carpeta.name
    n = 2
    while destino.exists():
        destino = papelera / f"{carpeta.name}-{n}"
        n += 1
    if carpeta.exists():
        carpeta.rename(destino)
    proyecto.estado = "borrado"
    proyecto.actualizado_en = _ahora()
    db.commit()
    return True


def restaurar_proyecto(db: Any, proyecto_id: int) -> bool:
    """Deshace el borrado: devuelve la carpeta desde la papelera (P18)."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None or proyecto.estado != "borrado":
        return False
    nombre_carpeta = Path(proyecto.carpeta_ruta).name
    papelera = PROJECT_ROOT / "storage" / "papelera"
    candidatos = sorted(
        (p for p in papelera.iterdir() if p.is_dir() and (p.name == nombre_carpeta or p.name.startswith(nombre_carpeta + "-"))),
        key=lambda p: p.stat().st_mtime, reverse=True,
    ) if papelera.exists() else []
    destino = _raiz_proyectos() / str(proyecto.marca_id) / nombre_carpeta
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        n = 2
        base = destino
        while destino.exists():
            destino = base.parent / f"{base.name}-{n}"
            n += 1
    proyecto.carpeta_ruta = str(destino)
    if candidatos:
        candidatos[0].rename(destino)
    proyecto.estado = "borrador"
    proyecto.actualizado_en = _ahora()
    db.commit()
    return True


def abrir_carpeta(db: Any, proyecto_id: int) -> Optional[str]:
    """Abre la carpeta del proyecto en el explorador (solo local, Windows)."""
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None or not proyecto.carpeta_ruta:
        return None
    ruta = Path(proyecto.carpeta_ruta)
    if not ruta.exists():
        return None
    import os

    os.startfile(str(ruta))  # noqa: S606 - solo local
    return str(ruta)
