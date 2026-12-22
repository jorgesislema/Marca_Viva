"""Conector Facebook (V2, aun vacio en V1)."""

from __future__ import annotations

from .vacio import _ConectorVacio


class ConectorFacebook(_ConectorVacio):
    nombre = "facebook"
    nombre_mostrado = "Facebook"
    permisos = ["pages_manage_posts", "pages_read_engagement", "read_comments"]
    limites = {
        "texto_max_caracteres": 63206,
        "imagen_formato": "jpg/png",
        "video_max_seg": 14400,
    }
    exige_revision_app = False
