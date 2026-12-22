"""Conector TikTok (V2, aun vacio en V1)."""

from __future__ import annotations

from .vacio import _ConectorVacio


class ConectorTiktok(_ConectorVacio):
    nombre = "tiktok"
    nombre_mostrado = "TikTok"
    # Verificacion 2026-12-22 (doc oficial TikTok Content Posting API):
    # video.publish = publicar directo; video.upload = subir borrador al inbox.
    # comment.query / comment.reply son de la API de comentarios (confirmar el dia
    # de construir).
    permisos = ["video.publish", "video.upload", "comment.query", "comment.reply"]
    limites = {
        "texto_max_caracteres": 2200,
        "video_max_seg": 600,
        "formatos_video": ["mp4", "webm", "mov"],
        "codecs_video": ["h264", "h265", "vp8", "vp9"],
        "fps_min_max": [23, 60],
        "dimensiones_px_min_max": [360, 4096],
        "tamano_max_gb": 4,
        # aspecto 9:16 NO es requisito de la API (solo 360-4096 px por lado).
    }
    exige_revision_app = True
