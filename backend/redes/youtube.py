"""Conector YouTube (V2, aun vacio en V1)."""

from __future__ import annotations

from .vacio import _ConectorVacio


class ConectorYoutube(_ConectorVacio):
    nombre = "youtube"
    nombre_mostrado = "YouTube"
    # P11-6 + verificacion 2026-12-22 (doc oficial YouTube Data API v3):
    # scopes OAuth reales. `youtube.upload` es el mas estrecho para subir;
    # `youtube.force-ssl` cubre comentarios/metricas (gestion/lectura).
    permisos = [
        "https://googleapis.com/auth/youtube.upload",
        "https://googleapis.com/auth/youtube.force-ssl",
    ]
    limites = {
        "video_max_caracteres_titulo": 100,
        "video_max_caracteres_descripcion": 5000,
        "formato_video": "mp4",
        "tamano_max_gib": 256,
        # duracion: sin limite fijo publicado por YouTube; depende de la cuenta.
    }
    exige_revision_app = True
