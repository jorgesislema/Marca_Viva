"""Proyectos: tipo de trabajo y carpeta propia (P18).

Cada proyecto tiene un tipo (`video` | `secuencia_animacion` | `set_publicitario`)
y una carpeta con subcarpetas segun el tipo. El tipo NO se cambia despues de
crear; se duplica como otro tipo si la persona se equivoca. La carpeta vive en
`storage/proyectos/<marca>/<AAAA-MM-DD>_<nombre-limpio>/` (ignorada por git).
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT
from ..models import Ajuste, Marca, Pieza, Proyecto, PublicacionTexto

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


# Mensajes fijos de carpeta (P21, ES; el frontend los mapea a EN por clave).
MSG_CARPETA_NO_ESCRIBIR = "No puedo escribir en esa carpeta. Elige otra."
MSG_CARPETA_SISTEMA = "Esa carpeta es del sistema. Elige una tuya, por ejemplo Documentos."
MSG_CARPETA_SIN_ESPACIO = "Falta espacio en ese disco. Elige otra carpeta."
CLAVE_AJUSTE_CARPETA = "carpeta_proyectos"
_UN_GB = 1024 * 1024 * 1024


def carpeta_default() -> Path:
    """Carpeta del programa por defecto: storage/proyectos/ (P18/P21)."""
    return _raiz_proyectos()


def obtener_carpeta_base(db: Any) -> Path:
    """Carpeta base elegida en Ajustes, o la del programa si no hay eleccion."""
    fila = db.get(Ajuste, CLAVE_AJUSTE_CARPETA)
    if fila is not None and (fila.valor or "").strip():
        return Path(fila.valor.strip())
    return carpeta_default()


def validar_carpeta_base(ruta: str | Path) -> Path:
    """Valida la carpeta elegida (P21): existe/creable, escribible, >=1 GB
    libre y no es del sistema ni de red ni la raiz del programa fuera de
    storage/. Devuelve la ruta absoluta resuelta."""
    texto = str(ruta or "").strip()
    if not texto:
        raise ValueError(MSG_CARPETA_NO_ESCRIBIR)
    if texto.startswith("\\\\") or texto.startswith("//"):
        raise ValueError(MSG_CARPETA_SISTEMA)
    try:
        resuelta = Path(texto).expanduser().resolve()
    except (OSError, RuntimeError) as exc:
        raise ValueError(MSG_CARPETA_NO_ESCRIBIR) from exc
    # Raiz de un disco (C:\), Windows y Program Files.
    normal = str(resuelta).lower().replace("/", "\\")
    if (
        str(resuelta) == resuelta.anchor
        or len(resuelta.parts) <= 1
        or normal.endswith("\\windows")
        or "\\program files" in normal
        or normal.startswith("\\")
    ):
        raise ValueError(MSG_CARPETA_SISTEMA)
    # Dentro del repo del programa solo vale bajo storage/.
    raiz_repo = PROJECT_ROOT.resolve()
    storage = (PROJECT_ROOT / "storage").resolve()
    try:
        resuelta.relative_to(raiz_repo)
        dentro_repo = True
    except ValueError:
        dentro_repo = False
    if dentro_repo and not resuelta.is_relative_to(storage):
        raise ValueError(MSG_CARPETA_SISTEMA)
    if resuelta.exists() and resuelta.is_file():
        raise ValueError(MSG_CARPETA_NO_ESCRIBIR)
    try:
        resuelta.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(MSG_CARPETA_NO_ESCRIBIR) from exc
    prueba = resuelta / ".marcaviva_prueba.tmp"
    try:
        prueba.write_text("ok", encoding="utf-8")
        prueba.unlink()
    except OSError as exc:
        raise ValueError(MSG_CARPETA_NO_ESCRIBIR) from exc
    try:
        if shutil.disk_usage(resuelta).free < _UN_GB:
            raise ValueError(MSG_CARPETA_SIN_ESPACIO)
    except OSError as exc:
        raise ValueError(MSG_CARPETA_NO_ESCRIBIR) from exc
    return resuelta


def guardar_carpeta_base(db: Any, ruta: str) -> Path:
    """Valida y guarda la carpeta elegida en la tabla ajuste (no en .env)."""
    resuelta = validar_carpeta_base(ruta)
    fila = db.get(Ajuste, CLAVE_AJUSTE_CARPETA)
    if fila is None:
        db.add(Ajuste(clave=CLAVE_AJUSTE_CARPETA, valor=str(resuelta), actualizado_en=_ahora()))
    else:
        fila.valor = str(resuelta)
        fila.actualizado_en = _ahora()
    db.commit()
    return resuelta


def restablecer_carpeta_base(db: Any) -> Path:
    """Vuelve a la carpeta del programa (storage/proyectos/)."""
    fila = db.get(Ajuste, CLAVE_AJUSTE_CARPETA)
    if fila is not None:
        db.delete(fila)
        db.commit()
    return carpeta_default()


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
    carpeta_base: str = "",
) -> Proyecto:
    """Crea la carpeta del proyecto y el registro. Sin gasto real.

    La carpeta vive en `<base>/<nombre-limpio-marca>/<fecha>_<nombre>/`, donde
    `<base>` es la elegida para este proyecto (`carpeta_base`), la de Ajustes
    o `storage/proyectos/` por defecto (P21).
    """
    if tipo not in TIPOS_PROYECTO:
        raise ValueError(f"Tipo de proyecto invalido: {tipo}")
    marca = db.get(Marca, marca_id)
    if marca is None:
        raise ValueError("Marca no encontrada.")
    if not (nombre or "").strip():
        raise ValueError("Falta el nombre del proyecto.")

    limpio = nombre_limpio(nombre)
    fecha = _ahora().strftime("%Y-%m-%d")
    if (carpeta_base or "").strip():
        base_raiz = validar_carpeta_base(carpeta_base)
    else:
        base_raiz_guardada = obtener_carpeta_base(db)
        if not base_raiz_guardada.exists():
            raise ValueError("La carpeta elegida ya no existe. Elige otra carpeta.")
        base_raiz = validar_carpeta_base(base_raiz_guardada)
    base = base_raiz / nombre_limpio(marca.nombre)
    base.mkdir(parents=True, exist_ok=True)
    # La ruta del proyecto queda DENTRO de la carpeta base elegida (P21).
    carpeta = _carpeta_unica(base, fecha, limpio).resolve()
    if not carpeta.is_relative_to(base.resolve()):
        raise ValueError("La ruta del proyecto quedo fuera de la carpeta elegida.")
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
        carpeta_base=str(Path(origen.carpeta_ruta).parent.parent) if origen.carpeta_ruta else "",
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
        shutil.move(str(carpeta), str(destino))  # move: rename no cruza de disco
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
    destino = Path(proyecto.carpeta_ruta) if proyecto.carpeta_ruta else _raiz_proyectos() / nombre_carpeta
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists():
        n = 2
        base = destino
        while destino.exists():
            destino = base.parent / f"{base.name}-{n}"
            n += 1
    proyecto.carpeta_ruta = str(destino)
    if candidatos:
        shutil.move(str(candidatos[0]), str(destino))  # move: rename no cruza de disco
    proyecto.estado = "borrador"
    proyecto.actualizado_en = _ahora()
    db.commit()
    return True


def guardar_referencias(db: Any, proyecto_id: int, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Guarda imagenes de referencia del usuario en 01_referencias (P18/P19).

    Acepta imagenes en base64 (subidas desde el asistente) o una nota con la
    ruta que la persona pego (queda en referencias.txt). El nombre se limpia
    para que nunca salga de la carpeta del proyecto.
    """
    proyecto = db.get(Proyecto, proyecto_id)
    if proyecto is None:
        raise ValueError("Proyecto no encontrado.")
    carpeta = Path(proyecto.carpeta_ruta) / "01_referencias"
    carpeta.mkdir(parents=True, exist_ok=True)
    guardadas: list[str] = []
    notas: list[str] = []
    for item in items or []:
        nombre = str(item.get("nombre") or "referencia")
        seguro = re.sub(r"[^A-Za-z0-9._-]", "_", Path(nombre).name).strip("._") or "referencia"
        contenido = str(item.get("contenido_base64") or "")
        if contenido:
            datos_b64 = contenido.split(",", 1)[-1] if contenido.startswith("data:") else contenido
            try:
                crudo = base64.b64decode(datos_b64, validate=False)
            except Exception as exc:
                raise ValueError("La imagen no se pudo leer.") from exc
            destino = carpeta / seguro
            n = 2
            while destino.exists():
                destino = carpeta / f"{seguro}-{n}"
                n += 1
            destino.write_bytes(crudo)
            guardadas.append(destino.name)
        nota = str(item.get("nota") or "").strip()
        if nota:
            notas.append(f"{seguro}: {nota}")
            guardadas.append(seguro)
    if notas:
        ruta_notas = carpeta / "referencias.txt"
        previo = ruta_notas.read_text(encoding="utf-8") if ruta_notas.exists() else ""
        ruta_notas.write_text(previo + "\n".join(notas) + "\n", encoding="utf-8")
    return {"guardadas": guardadas, "carpeta": str(carpeta)}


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
