"""Conector Instagram (V2, aun vacio en V1)."""

from __future__ import annotations

from .vacio import _ConectorVacio


class ConectorInstagram(_ConectorVacio):
    nombre = "instagram"
    nombre_mostrado = "Instagram"
    permisos = ["content_publish", "read_comments", "manage_comments", "read_metrics"]
    limites = {
        "texto_max_caracteres": 2200,
        "imagen_formato": "jpg/png",
        "video_max_seg": 90,
        "aspectos": ["1:1", "4:5", "9:16"],
    }
    exige_revision_app = False
