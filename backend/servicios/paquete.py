"""Exportar paquete en V1 (P09, Entregas en V1).

"Exportar paquete": una carpeta con la pieza, el texto, los hashtags y la hora
sugerida. NO se publica en redes. El cliente tiene botones para copiar el texto
y descargar el archivo.

El paquete se guarda en la boveda (`bovedas/<marca_id>/paquetes/paquete_<id>/`)
y queda registrado en la tabla `paquete`.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..config import PROJECT_ROOT
from ..idiomas import t
from ..models import Paquete, Pieza, PublicacionTexto


def _raiz() -> Path:
    import os

    return Path(os.environ.get("MARCAVIVA_BOVEDA_ROOT") or (PROJECT_ROOT / "bovedas"))


def _paquetes_dir(marca_id: int) -> Path:
    return _raiz() / str(marca_id) / "paquetes"


def exportar_paquete(
    db: Session,
    marca_id: int,
    publicacion_id: int,
    *,
    idioma: str = "es",
    pieza_id: int | None = None,
) -> Optional[Paquete]:
    """Crea el paquete (carpeta + texto + hashtags + hora) sin publicar.

    La pieza se toma de `pieza_id` si se pasa; si no, de la primera pieza
    aprobada de la marca (imagen, secuencia o video).
    """
    pub = db.get(PublicacionTexto, publicacion_id)
    if pub is None or pub.marca_id != marca_id:
        return None
    if pub.estado != "aprobado":
        return None

    pieza = db.get(Pieza, pieza_id) if pieza_id else None
    if pieza is None:
        pieza = (
            db.query(Pieza)
            .filter(Pieza.marca_id == marca_id, Pieza.estado == "aprobado")
            .order_by(Pieza.id.desc())
            .first()
        )

    # P16 Parte 3: revision final completa ANTES de exportar. Si el Revisor
    # dice "bloqueado", no se exporta (regla: humano decide, nada sale sin
    # pasar; la excepcion unica es la lista_permitida de la marca).
    from .originalidad import revisar_pieza

    if pieza is not None and pieza.tipo != "secuencia":
        revision = revisar_pieza(db, pieza, texto=pub.texto, idioma=idioma)
        if revision["resultado"] == "bloqueado":
            db.rollback()
            raise ValueError(t("bloqueado_no_exportar", idioma))
        # La procedencia refleja el resultado del Revisor.
        try:
            from ..models import Procedencia

            proc = db.query(Procedencia).filter(Procedencia.pieza_id == pieza.id).order_by(Procedencia.id.desc()).first()
            if proc is not None:
                proc.resultado_revisor = revision["resultado"]
                db.commit()
        except Exception:
            db.rollback()

    detalle = pub.detalle or {}
    hora_sugerida = str(detalle.get("hora_sugerida", "") or "")
    hashtags = list(pub.hashtags or [])

    paquete = Paquete(
        marca_id=marca_id,
        publicacion_id=pub.id,
        pieza_id=pieza.id if pieza else None,
        ruta="",
        texto=pub.texto,
        hashtags=hashtags,
        hora_sugerida=hora_sugerida,
    )
    db.add(paquete)
    db.flush()

    carpeta = _paquetes_dir(marca_id) / f"paquete_{paquete.id}"
    carpeta.mkdir(parents=True, exist_ok=True)

    # Copiar la pieza (imagen/secuencia/video) a la carpeta.
    archivos: list[dict[str, str]] = []
    if pieza and pieza.ruta:
        origen = Path(pieza.ruta)
        if origen.exists() and origen.is_file():
            destino = carpeta / f"pieza{origen.suffix or '.bin'}"
            shutil.copy2(origen, destino)
            archivos.append({"nombre": destino.name, "ruta": str(destino)})
        elif origen.exists() and origen.is_dir():
            # Secuencia: copiar el manifest y los keyframes referenciados.
            for f in sorted(origen.parent.rglob("*")):
                if f.is_file() and f.suffix in {".json", ".png", ".jpg", ".jpeg"}:
                    try:
                        destino = carpeta / f.name
                        shutil.copy2(f, destino)
                        archivos.append({"nombre": destino.name, "ruta": str(destino)})
                    except OSError:
                        continue

    # Texto + hashtags + hora en un manifest legible.
    manifest = {
        "marca_id": marca_id,
        "publicacion_id": pub.id,
        "plataforma": pub.plataforma,
        "version": pub.version,
        "texto": pub.texto,
        "hashtags": hashtags,
        "hora_sugerida": hora_sugerida,
        "pieza_id": pieza.id if pieza else None,
        "pieza_ruta": str(pieza.ruta) if pieza else "",
        "archivos": archivos,
        "exportado_en": datetime.now(timezone.utc).isoformat(),
    }
    (carpeta / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (carpeta / "texto.txt").write_text(
        pub.texto + ("\n\n" + " ".join(hashtags) if hashtags else ""),
        encoding="utf-8",
    )

    # P16 Parte 4: el paquete exportado incluye la procedencia legible.
    if pieza is not None:
        from .originalidad import leer_procedencia, procedencia_a_markdown

        proc = leer_procedencia(db, pieza.id)
        if proc is not None:
            (carpeta / "procedencia.json").write_text(
                json.dumps(proc, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            (carpeta / "procedencia.md").write_text(
                procedencia_a_markdown(proc), encoding="utf-8"
            )
            manifest["procedencia"] = proc

    paquete.ruta = str(carpeta)
    db.commit()
    return paquete


def paquete_salida(paquete: Paquete) -> dict[str, Any]:
    """Vista del paquete para el cliente (sin publicar en redes)."""
    return {
        "id": paquete.id,
        "marca_id": paquete.marca_id,
        "publicacion_id": paquete.publicacion_id,
        "pieza_id": paquete.pieza_id,
        "ruta": paquete.ruta,
        "texto": paquete.texto,
        "hashtags": paquete.hashtags or [],
        "hora_sugerida": paquete.hora_sugerida,
        "creado_en": paquete.creado_en.isoformat() if paquete.creado_en else None,
        "copiar_texto": paquete.texto + ("\n\n" + " ".join(paquete.hashtags or []) if paquete.hashtags else ""),
    }
