"""Conector "Exportar a carpeta" (V1, real).

Implementa `publicar` guardando un paquete completo en `salidas/<marca>/<fecha>/`
con la pieza, el texto, los hashtags y la hora sugerida. NO hace llamadas a
ninguna red. Las otras 4 acciones devuelven "no disponible en V1".

Reglas P11:
- Toda publicacion exige Puerta 3 aprobada + interruptor "Hecho con IA" definido.
- Nunca se publica en silencio ni se promete una fecha.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from ..config import PROJECT_ROOT
from ..models import Pieza, PublicacionTexto
from .base import ConectorRed, ResultadoConector, exito, fallo


def _raiz() -> Path:
    import os

    return Path(os.environ.get("MARCAVIVA_SALIDAS_ROOT") or (PROJECT_ROOT / "salidas"))


class ConectorCarpeta(ConectorRed):
    """Exporta a carpeta. Unico conector real en V1."""

    nombre = "carpeta"
    nombre_mostrado = "Exportar a carpeta"
    disponible_v1 = True
    permisos: list[str] = []
    limites: dict[str, Any] = {
        "tipo": "carpeta local",
        "sin_limite_caracteres": True,
        "publica_en_red": False,
    }
    exige_revision_app = False

    def conectar_cuenta(self, db: Session, marca_id: int) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")

    def publicar(
        self,
        db: Session,
        marca_id: int,
        pieza_id: int,
        texto_id: int,
        programacion: dict[str, Any] | None = None,
    ) -> ResultadoConector:
        """Guarda el paquete en `salidas/<marca>/<fecha>/`."""
        pub = db.get(PublicacionTexto, texto_id)
        if pub is None or pub.marca_id != marca_id:
            return fallo(self.nombre, "pub_no_encontrada")
        # P11-7: Puerta 3 aprobada + interruptor "Hecho con IA" definido.
        if pub.estado != "aprobado":
            return fallo(self.nombre, "pub_no_aprobada")
        hecho_con_ia = (pub.detalle or {}).get("hecho_con_ia")
        if hecho_con_ia is None:
            return fallo(self.nombre, "pub_sin_ia")

        pieza = db.get(Pieza, pieza_id)
        if pieza is None or pieza.marca_id != marca_id:
            return fallo(self.nombre, "pieza_no_encontrada")

        fecha = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        carpeta = _raiz() / str(marca_id) / fecha
        carpeta.mkdir(parents=True, exist_ok=True)

        detalle = pub.detalle or {}
        hashtags = list(pub.hashtags or [])
        hora_sugerida = str(detalle.get("hora_sugerida", "") or "")
        programacion = programacion or {}

        archivos: list[dict[str, str]] = []
        # Copiar la pieza (archivo o carpeta de secuencia).
        if pieza.ruta:
            origen = Path(pieza.ruta)
            if origen.exists() and origen.is_file():
                destino = carpeta / f"pieza{origen.suffix or '.bin'}"
                shutil.copy2(origen, destino)
                archivos.append({"nombre": destino.name, "ruta": str(destino)})
            elif origen.exists() and origen.is_dir():
                for f in sorted(origen.parent.rglob("*")):
                    if f.is_file() and f.suffix in {".json", ".png", ".jpg", ".jpeg", ".mp4"}:
                        try:
                            destino = carpeta / f.name
                            shutil.copy2(f, destino)
                            archivos.append({"nombre": destino.name, "ruta": str(destino)})
                        except OSError:
                            continue

        manifest = {
            "conector": self.nombre,
            "marca_id": marca_id,
            "pieza_id": pieza.id,
            "publicacion_id": pub.id,
            "plataforma": pub.plataforma,
            "version": pub.version,
            "texto": pub.texto,
            "hashtags": hashtags,
            "hora_sugerida": hora_sugerida,
            "hecho_con_ia": hecho_con_ia,
            "programacion": programacion,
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

        return exito(
            self.nombre,
            ruta=str(carpeta),
            archivos=archivos,
            texto=pub.texto,
            hashtags=hashtags,
            hora_sugerida=hora_sugerida,
            publico_en_red=False,
        )

    def leer_comentarios(self, db: Session, marca_id: int, publicacion_id: int) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")

    def responder_comentario(
        self, db: Session, marca_id: int, comentario_id: int, texto: str
    ) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")

    def leer_metricas(self, db: Session, marca_id: int, publicacion_id: int) -> ResultadoConector:
        return fallo(self.nombre, "no_disponible_v1")
