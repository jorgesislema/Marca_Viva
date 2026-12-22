"""Conector TikTok (V2, aun vacio en V1)."""

from __future__ import annotations

from .vacio import _ConectorVacio


class ConectorTiktok(_ConectorVacio):
    nombre = "tiktok"
    nombre_mostrado = "TikTok"
    permisos = ["video.upload", "video.list", "comment.query", "comment.reply"]
    limites = {
        "texto_max_caracteres": 2200,
        "video_max_seg": 600,
        "aspecto": "9:16",
    }
    exige_revision_app = True
