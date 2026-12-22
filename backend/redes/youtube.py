"""Conector YouTube (V2, aun vacio en V1)."""

from __future__ import annotations

from .vacio import _ConectorVacio


class ConectorYoutube(_ConectorVacio):
    nombre = "youtube"
    nombre_mostrado = "YouTube"
    # P11-6: permisos que pedira, limites y revision de la app. Se verifican
    # el dia de construir (ver `docs_internas/v2_conectores.md`).
    permisos = ["upload", "read_comments", "manage_comments", "read_metrics"]
    limites = {
        "video_max_caracteres_titulo": 100,
        "video_max_caracteres_descripcion": 5000,
        "formato_video": "mp4",
        "duracion_max_seg": 900,
    }
    exige_revision_app = True
